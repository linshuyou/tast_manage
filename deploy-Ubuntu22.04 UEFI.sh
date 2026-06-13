#!/bin/bash
# 一键部署脚本 - 用于 Ubuntu 22.04 UEFI 服务器（MySQL 空密码初始状态）
# 请以 root 用户或具有 sudo 权限的用户执行

set -e  # 遇到错误立即退出

echo "========================================="
echo "开始部署 Task Management 网站"
echo "========================================="

# 1. 更新系统并安装必要软件
echo "1. 更新系统并安装必要软件..."
apt update && apt upgrade -y
apt install -y python3 python3-venv python3-pip git mysql-server

# 2. 启动 MySQL 并设置开机自启
echo "2. 启动 MySQL 服务..."
systemctl start mysql
systemctl enable mysql

# 3. 设置 MySQL root 密码（初始密码为空 -> 设置为 rootpassword）
echo "3. 设置 MySQL root 密码为 rootpassword..."
# 检查是否已设置密码（能否用空密码登录）
if mysql -u root -e "SELECT 1" >/dev/null 2>&1; then
    # 空密码可以登录，设置密码
    mysqladmin -u root password 'rootpassword'
    echo "   MySQL root 密码已设置为 rootpassword"
else
    # 可能已有密码，尝试用 rootpassword 登录测试
    if mysql -u root -prootpassword -e "SELECT 1" >/dev/null 2>&1; then
        echo "   MySQL root 密码已经是 rootpassword，无需修改"
    else
        echo "   MySQL root 密码不为空且不是 rootpassword，请手动处理"
        exit 1
    fi
fi

# 4. 创建项目目录
echo "4. 创建项目目录 /var/www/tast_manage ..."
mkdir -p /var/www/tast_manage
chown $SUDO_USER:$SUDO_USER /var/www/tast_manage || chown root:root /var/www/tast_manage
cd /var/www/tast_manage

# 5. 克隆代码仓库
echo "5. 克隆代码仓库..."
if [ -d ".git" ]; then
    echo "   仓库已存在，执行 git pull..."
    git pull origin main
else
    git clone https://github.com/linshuyou/tast_manage.git .
fi

# 6. 创建 Python 虚拟环境并安装依赖
echo "6. 创建虚拟环境并安装依赖..."
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
deactivate

# 7. 初始化数据库表结构（会自动创建数据库 task_management）
echo "7. 初始化数据库表结构..."
source venv/bin/activate
# 确保配置文件中的 DATABASE_URL 为 mysql+aiomysql://root:rootpassword@localhost:3306/task_management?charset=utf8mb4
# 如果项目中有 .env 文件或 config.py，请确保密码匹配；这里直接执行 init_db.py
python init_db.py
deactivate

# 8. 创建 systemd 服务文件
echo "8. 创建 systemd 服务文件..."
cat > /etc/systemd/system/task_manage.service <<EOF
[Unit]
Description=Task Management FastAPI App
After=network.target mysql.service
Wants=mysql.service

[Service]
Type=simple
User=root
WorkingDirectory=/var/www/tast_manage
ExecStart=/var/www/tast_manage/venv/bin/gunicorn main:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

# 9. 重新加载 systemd 并启动服务
echo "9. 启动服务并设置开机自启..."
systemctl daemon-reload
systemctl enable task_manage
systemctl start task_manage

# 10. 检查服务状态
echo "10. 检查服务状态..."
systemctl status task_manage --no-pager

# 11. 创建更新脚本
echo "11. 创建更新脚本 update.sh..."
cat > /var/www/tast_manage/update.sh <<'EOF'
#!/bin/bash
# 更新脚本
sudo systemctl stop task_manage
cd /var/www/tast_manage
git pull origin main
source venv/bin/activate
pip install -r requirements.txt --upgrade
# 如果数据库结构有变更，取消下一行注释
# python init_db.py
sudo systemctl start task_manage
sudo systemctl status task_manage --no-pager
EOF

chmod +x /var/www/tast_manage/update.sh

echo "========================================="
echo "部署完成！"
echo "请访问 http://$(curl -s ifconfig.me):8000 测试网站"
echo "========================================="