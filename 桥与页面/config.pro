! Creo10Skill POC——把 Creo 的 config.pro 复制到你的 Creo 启动目录，或用它替换启动目录里的同名文件。
! 其中 web_browser_homepage 必须指向下面 start-bridge.ps1 起的静态服务（默认 8765）。

web_browser_homepage http://127.0.0.1:8765/index.html
web_link_proe_read yes
web_link_proe_write yes
web_link_file_read yes
web_link_file_write yes
web_browser_in_separate_window no
mass_property_calculate automatic

! 公制模板：改成你本机 Creo 安装目录下的绝对路径（脚本会自动探测，可不改）。
! 注意：桥的 create_part op（工具层未暴露）走 S.CreatePart，不读这一行；公制件请用 copy_model 复制该模板。
! template_solidpart C:/Program Files/PTC/Creo 10.0.0.0/Common Files/templates/mmns_part_solid_abs.prt
