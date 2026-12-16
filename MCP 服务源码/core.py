"""执行核：运行上下文、证据、验证、门禁（不依赖任何第三方库）。

不变式（照搬 SolidWorks 版，全部硬约束）：
1. completed 必须有至少一条 verification 记录，且无 required check 为 FAIL/BLOCKED；
2. 顶层 PASS 不得覆盖任一 required check 的 FAIL；
3. blocked 永远向上传播，不降级为 warn；
4. 重试上限 2 次，超限即 blocked；
5. trace 写失败不得中断执行。
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid

import catalog
import env

OUT_ROOT = env.OUT_ROOT
LOG_ROOT = env.LOG_ROOT
RUN_ROOT = os.path.join(LOG_ROOT, "runs")
EVIDENCE_LOG = os.path.join(LOG_ROOT, "mcp_evidence.jsonl")
VENV_PY = env.VENV_PY
OCP_CLI = env.OCP_CLI
RECIPES = env.RECIPES
MAX_RETRIES = 2


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def new_run_id():
    return "r-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_facts(path):
    """产物事实；不存在返回 None（不抛异常，让门禁去判）。"""
    if not path or not os.path.isfile(path):
        return None
    st = os.stat(path)
    return {
        "path": os.path.abspath(path).replace("\\", "/"),
        "bytes": st.st_size,
        "mtime": st.st_mtime,
        "mtime_iso": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
        "sha256": sha256_file(path),
    }


def _append_jsonl(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False  # 证据降级但不阻塞执行（不变式 5）


def ocp_check_step(step_path, timeout=120):
    """用 venv(cadquery/OCP) 回读 STEP：体积/面积/包围盒/闭合与拓扑有效性。"""
    if not os.path.isfile(VENV_PY):
        return {"ok": False, "error": f"venv python missing: {VENV_PY}"}
    probe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocp_probe.py")
    cmd = ([VENV_PY, probe, "check-step", step_path] if os.path.isfile(probe)
           else [VENV_PY, OCP_CLI, "check-step", step_path])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return {"ok": False, "error": f"ocp check failed: {e}"}
    if p.returncode != 0:
        return {"ok": False, "error": (p.stderr or p.stdout or "")[-800:]}
    try:
        data = json.loads(p.stdout)
    except Exception:
        return {"ok": False, "error": f"non-json: {p.stdout[:300]}"}
    if "error" in data:
        return {"ok": False, "error": data["error"]}
    data["ok"] = True
    return data


def ocp_predict_cut(base_step, cutter_step, timeout=180):
    """减料体积预测 = 基础件与 cutter 的交集体积。"""
    if not os.path.isfile(VENV_PY):
        return {"ok": False, "error": f"venv python missing: {VENV_PY}"}
    try:
        p = subprocess.run(
            [VENV_PY, OCP_CLI, "predict-delta", base_step, cutter_step],
            capture_output=True, text=True, timeout=timeout,
        )
    except Exception as e:
        return {"ok": False, "error": f"ocp predict failed: {e}"}
    if p.returncode != 0:
        return {"ok": False, "error": (p.stderr or p.stdout or "")[-800:]}
    try:
        return {"ok": True, **json.loads(p.stdout)}
    except Exception:
        return {"ok": False, "error": f"non-json: {p.stdout[:300]}"}


class Check:
    """一条验证记录：PASS / WARN / FAIL / BLOCKED。"""

    __slots__ = ("name", "status", "detail", "required")

    def __init__(self, name, status, detail="", required=False):
        self.name = name
        assert status in ("PASS", "WARN", "FAIL", "BLOCKED")
        self.status = status
        self.detail = detail
        self.required = required

    def to_dict(self):
        return {"name": self.name, "status": self.status,
                "required": self.required, "detail": self.detail}


class Run:
    def __init__(self, task_type, tool, args=None):
        self.run_id = new_run_id()
        self.task_type = task_type
        self.tool = tool
        self.args = args or {}
        self.started_at = time.time()
        self.started_iso = now_iso()
        self.state = "created"
        self.checks = []
        self.evidence = []
        self.data = {}
        self.error = None
        self.recovery = None
        self.attempt = 0
        self.produced_this_run = None
        self.trace_path = os.path.join(RUN_ROOT, self.run_id + ".jsonl")

    # ---- 状态机 ----
    def start(self):
        self.state = "running"
        self.trace("run.started", task_type=self.task_type, tool=self.tool)
        return self

    def trace(self, stage, **kw):
        rec = {"run_id": self.run_id, "t": now_iso(), "stage": stage}
        rec.update(kw)
        _append_jsonl(self.trace_path, rec)
        _append_jsonl(EVIDENCE_LOG, rec)

    def add_evidence(self, kind, **kw):
        item = {"kind": kind}
        item.update(kw)
        self.evidence.append(item)
        return item

    def artifact(self, path, note=""):
        facts = file_facts(path)
        if facts:
            self.add_evidence(kind="artifact", note=note, **facts)
        return facts

    def check(self, name, ok, detail="", required=None):
        """ok: True/False/None → PASS/FAIL/BLOCKED。"""
        status = "PASS" if ok is True else ("FAIL" if ok is False else "BLOCKED")
        c = Check(name, status, detail, required=bool(required))
        self.checks.append(c)
        return c

    def warn(self, name, detail=""):
        c = Check(name, "WARN", detail)
        self.checks.append(c)
        return c

    # ---- 门禁 ----
    def gate(self):
        # 表的必检项 ∪ 执行时标记 required 的项：任何一处 BLOCKED/FAIL 都不得完成
        required = list(catalog.GATE_REQUIRED.get(self.task_type, []))
        for c in self.checks:
            if c.required and c.name not in required:
                required.append(c.name)
        by_name = {c.name: c for c in self.checks}
        missing, failed = [], []
        for name in required:
            c = by_name.get(name)
            if c is None:
                missing.append(name)
            elif c.status != "PASS":
                failed.append({"name": name, "status": c.status, "detail": c.detail})
        passed = not missing and not failed
        # 不变式 2：顶层不得掩盖 required FAIL；不变式 1：无验证记录不得 completed
        if passed and not self.checks:
            passed = False
            missing.append("verification_record")
        self.trace("gate", task_type=self.task_type, pass_=passed,
                   missing=missing, failed=failed)
        return {"pass": passed, "required": required, "missing": missing, "failed": failed}

    def finish(self):
        g = self.gate()
        if self.error and self.error.get("kind") in ("capability_gap", "tool_unavailable"):
            self.state = "blocked"
        elif g["pass"]:
            self.state = "completed"
        elif self.error:
            self.state = "blocked" if self.error.get("kind") != "fatal" else "failed"
        else:
            self.state = "blocked"
        self.trace("run.finished", state=self.state, gate=g)
        self.persist()
        return self.envelope(gate=g)

    def block(self, kind, message, detail=None, hint=None):
        decision, default_hint = catalog.ERROR_RECOVERY.get(kind, ("block", ""))
        self.error = {"kind": kind, "message": message, "detail": detail or {}}
        self.recovery = {"decision": decision, "hint": hint or default_hint}
        self.state = "blocked"
        self.trace("run.error", kind=kind, message=message)
        return self

    # ---- 序列化 ----
    def envelope(self, gate=None):
        return {
            "ok": self.state == "completed",
            "run_id": self.run_id,
            "status": self.state,
            "tool": self.tool,
            "task_type": self.task_type,
            "data": self.data,
            "verification": [c.to_dict() for c in self.checks],
            "evidence": self.evidence,
            "gate": gate or {"pass": None},
            "produced_this_run": self.produced_this_run,
            "error": self.error,
            "recovery": self.recovery,
            "started_at": self.started_iso,
            "finished_at": now_iso(),
            "trace": self.trace_path.replace("\\", "/"),
        }

    def persist(self):
        os.makedirs(RUN_ROOT, exist_ok=True)
        try:
            with open(os.path.join(RUN_ROOT, self.run_id + ".json"), "w", encoding="utf-8") as f:
                json.dump(self.envelope(), f, ensure_ascii=False, indent=2)
        except Exception:
            pass


def load_run(run_id):
    path = os.path.join(RUN_ROOT, run_id + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def rel_err(a, b):
    if not b:
        return None
    return abs(a - b) / abs(b)
