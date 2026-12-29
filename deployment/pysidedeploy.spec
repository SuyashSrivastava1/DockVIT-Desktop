[app]
title = DockVIT
project_dir = .
input_file = main.py
exec_directory = dist
icon = dockvit/desktop/resources/icons/dockvit.svg

[python]
python_path = /opt/dockvit/venv/bin/python3
packages = PySide6,supabase,docker,psutil,pydantic,pydantic_settings,httpx

[buildozer]
mode = release
