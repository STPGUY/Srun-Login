# srun-login 

杭州电子科技大学校园网 Wi-Fi 登录 / 深澜（srun）校园网模拟登录

重写互联网上现存的登陆脚本，适应2024年暑假后的网络变化，支持`生活区`和`教学区`的登录认证，同时支持`多用户账号`定时切换登录

## 开始使用

```bash
# 安装依赖
cd srun-login && pip3 install -r requirements.txt

# 创建并编辑auth.json
cat<<EOF>auth.json
[
  {"username": "你的学号", "password": "你的密码"},
  {"username": "她的学号", "password": "她的密码"},
  {"username": "他的学号", "password": "他的密码"} 
]
EOF

# 运行
nohup python3 login.py &
```

## linux配置开机自启

```yaml
[Unit]
Description=srun login

[Service]
Type=simple
User=root
ExecStart=python3 /path/to/your/file.py
WorkingDirectory=/path/to/your/dir

[Install]
WantedBy=multi-user.target
```

## windows配置开机自启

1. 确保 `python` 已加入 `PATH`，且已安装 `requirements.txt` 中的依赖；若未加入 `PATH`，可在项目目录创建 `.python-path`，首行写入解释器完整路径（该文件已被 Git 忽略）
2. 按 `Win + R`，输入 `shell:startup` 打开启动文件夹
3. 将 `start_wifi.bat` 的快捷方式放入该文件夹

## License

MIT License
