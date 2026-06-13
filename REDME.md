# 任务管理系统 - 技术规格说明书

## 1. 项目概述

**项目名称**: 任务管理系统 (Task Management System)
**项目类型**: 纯Python基于API接口的异步加载Web应用
**核心功能**: 支持用户管理、项目团队管理、任务管理（包含父子任务关系、里程碑进度）的企业级任务管理平台
**技术架构**: FastAPI后端 + MySQL数据库 + 异步API接口 + 前端异步加载

## 2. 技术栈

- **后端框架**: FastAPI (Python 3.8+)
- **数据库**: MySQL 5.7.27
- **数据库配置**: Host: 10.0.0.23, User: root, Password: rootadmin
- **ORM**: SQLAlchemy (异步)
- **认证**: JWT Token
- **前端**: 原生HTML/CSS/JavaScript (支持异步加载)

## 3. 数据库设计

### 3.1 用户表 (users)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | 用户ID |
| username | VARCHAR(50) UNIQUE | 用户名 |
| password | VARCHAR(255) | 密码(加密存储) |
| name | VARCHAR(50) | 姓名 |
| email | VARCHAR(100) | 邮箱 |
| department | VARCHAR(100) | 单位/部门 |
| role | ENUM('admin', 'user') | 角色 |
| superior_id | INT | 上级ID |
| status | ENUM('normal', 'disabled') | 状态 |
| notification_inapp | BOOLEAN | 站内通知 |
| notification_email | BOOLEAN | 邮件通知 |
| created_at | DATETIME | 创建时间 |
| updated_at | DATETIME | 更新时间 |

### 3.2 项目表 (projects)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | 项目ID |
| name | VARCHAR(100) | 项目名称 |
| description | TEXT | 项目简介 |
| status | ENUM('ongoing', 'ended', 'disabled') | 项目状态 |
| creator_id | INT | 创建者ID |
| start_time | DATE | 开始时间 |
| end_time | DATE | 结束时间 |
| created_at | DATETIME | 创建时间 |
| updated_at | DATETIME | 更新时间 |

### 3.3 项目成员表 (project_members)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | ID |
| project_id | INT | 项目ID |
| user_id | INT | 用户ID |
| joined_at | DATETIME | 加入时间 |

### 3.4 任务表 (tasks)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | 任务ID |
| title | VARCHAR(200) | 任务标题 |
| goal | TEXT | 任务目标 |
| urgency | ENUM('urgent', 'normal') | 紧急程度 |
| importance | ENUM('important', 'normal') | 重要程度 |
| task_type | ENUM('consult', 'service', 'maintain', 'special') | 任务类型 |
| status | ENUM('pending', 'not_started', 'in_progress', 'suspended', 'completed') | 任务状态 |
| deadline | DATETIME | 截止时间 |
| completion_time | DATETIME | 完成时间 |
| creator_id | INT | 创建人 |
| responsible_id | INT | 责任人 |
| project_id | INT | 归属项目 |
| parent_id | INT | 父任务ID |
| progress | INT | 进度(0-100) |
| created_at | DATETIME | 创建时间 |
| updated_at | DATETIME | 更新时间 |

### 3.5 任务动态表 (task_activities)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | ID |
| task_id | INT | 任务ID |
| user_id | INT | 操作用户ID |
| content | TEXT | 内容 |
| activity_type | ENUM('change', 'progress') | 类型(变更/进展) |
| created_at | DATETIME | 时间 |

### 3.6 附件表 (attachments)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | ID |
| task_id | INT | 任务ID |
| filename | VARCHAR(255) | 文件名 |
| filepath | VARCHAR(500) | 存储路径 |
| uploaded_by | INT | 上传用户 |
| uploaded_at | DATETIME | 上传时间 |

### 3.7 项目创建关系表 (user_created_projects)
| 字段名 | 类型 | 说明 |
|--------|------|------|
| id | INT PRIMARY KEY AUTO_INCREMENT | ID |
| user_id | INT | 用户ID |
| project_id | INT | 项目ID |

## 4. API接口设计

### 4.1 认证接口
- POST /api/auth/login - 用户登录
- POST /api/auth/logout - 用户登出
- GET /api/auth/me - 获取当前用户信息

### 4.2 用户管理接口
- GET /api/users - 获取用户列表(管理员)
- GET /api/users/{id} - 获取用户详情
- PUT /api/users/{id} - 更新用户信息(管理员)
- DELETE /api/users/{id} - 删除用户(管理员)

### 4.3 项目管理接口
- GET /api/projects - 获取项目列表
- GET /api/projects/{id} - 获取项目详情
- POST /api/projects - 创建项目
- PUT /api/projects/{id} - 更新项目
- DELETE /api/projects/{id} - 删除项目

### 4.4 任务管理接口
- GET /api/tasks - 获取任务列表
- GET /api/tasks/{id} - 获取任务详情
- POST /api/tasks - 创建任务
- PUT /api/tasks/{id} - 更新任务
- DELETE /api/tasks/{id} - 删除任务
- GET /api/tasks/{id}/activities - 获取任务动态
- POST /api/tasks/{id}/activities - 添加任务动态
- POST /api/tasks/{id}/attachments - 上传附件
- DELETE /api/attachments/{id} - 删除附件

### 4.5 个人设置接口
- GET /api/settings/profile - 获取个人信息
- PUT /api/settings/profile - 更新个人信息
- PUT /api/settings/password - 修改密码

## 5. 页面设计

### 5.1 登录页面 (/login.html)
- 用户名/密码输入框
- 登录按钮
- 异步加载框架

### 5.2 用户管理页面 (/users.html)
- 仅管理员可见
- 多条件筛选栏(状态、项目)
- 关键词搜索
- 用户列表表格(可编辑)

### 5.3 项目团队页面 (/projects.html)
- 所有用户可见
- 多条件筛选栏(项目状态、时间范围)
- 关键词搜索
- 项目列表卡片

### 5.4 任务详情页面 (/task-detail.html)
- 显示任务完整信息
- 父子任务关系展示
- 里程碑进度条
- 任务动态时间线
- 附件管理

### 5.5 新建任务页面 (/task-new.html)
- 任务基本信息表单
- 里程碑子任务表单
- 附件上传

### 5.6 任务看板页面 (/kanban.html)
- 四象限视图
- 时间线甘特图
- 任务统计
- 新建任务按钮

### 5.7 任务列表页面 (/task-list.html)
- 列表展示
- 筛选功能
- 搜索功能

### 5.8 个人设置页面 (/settings.html)
- 基本信息模块
- 修改密码模块
- 通知设置模块

## 6. 权限控制

| 角色 | 用户管理 | 项目管理 | 任务管理 | 个人设置 |
|------|----------|----------|----------|----------|
| 管理员 | 全部 | 全部 | 全部 | 全部 |
| 普通用户 | 无 | 仅自己创建 | 仅自己创建/参与 | 全部 |

## 7. 异步加载机制

1. 页面框架首先加载
2. 各模块内容通过API异步加载
3. 使用loading状态提升用户体验
4. 错误重试机制

## 8. 紧急程度自动调整

- 每小时触发一次检查
- 距离截止时间≤24小时时自动设置为紧急
