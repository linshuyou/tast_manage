from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload
from typing import List, Optional
from datetime import datetime, date, timedelta
from contextlib import asynccontextmanager
import os
import aiofiles
import shutil
from pathlib import Path

from config import settings, now_aware, now_local, parse_datetime_tz
from models import (
    User, Project, ProjectMember, Task, TaskActivity, Attachment,
    UserCreatedProject, get_db, init_db
)
from schemas import (
    UserCreate, UserUpdate, UserResponse, UserRole, UserStatus,
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectSimple, ProjectStatus,
    TaskCreate, TaskUpdate, TaskResponse, TaskSimple, TaskStatus, TaskType, Urgency, Importance,
    TaskActivityCreate, TaskActivityResponse, AttachmentResponse,
    PasswordChange, LoginRequest, LoginResponse, ProfileUpdate, NotificationSettings,
    ProjectMemberResponse, ActivityType
)
from pydantic import BaseModel
from auth import (
    verify_password, get_password_hash, create_access_token,
    get_current_user, get_current_active_user, require_admin
)
from scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="任务管理系统", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/templates", StaticFiles(directory="templates", html=True), name="static")


async def user_to_response(user: User, db: AsyncSession) -> UserResponse:
    created_projects_result = await db.execute(
        select(Project).join(UserCreatedProject).where(UserCreatedProject.user_id == user.id)
    )
    created_projects = created_projects_result.scalars().all()

    participated_result = await db.execute(
        select(Project).join(ProjectMember).where(ProjectMember.user_id == user.id)
    )
    participated_projects = participated_result.scalars().all()

    return UserResponse(
        id=user.id,
        username=user.username,
        name=user.name,
        email=user.email,
        department=user.department,
        role=user.role,
        superior_id=user.superior_id,
        status=user.status,
        notification_inapp=user.notification_inapp,
        notification_email=user.notification_email,
        created_at=user.created_at,
        updated_at=user.updated_at,
        created_projects=[ProjectSimple(id=p.id, name=p.name, status=p.status) for p in created_projects],
        participated_projects=[ProjectSimple(id=p.id, name=p.name, status=p.status) for p in participated_projects]
    )


async def task_to_response(task: Task, db: AsyncSession, include_children: bool = True) -> TaskResponse:
    creator_result = await db.execute(select(User).where(User.id == task.creator_id))
    creator = creator_result.scalar_one_or_none()

    responsible = None
    if task.responsible_id:
        resp_result = await db.execute(select(User).where(User.id == task.responsible_id))
        responsible = resp_result.scalar_one_or_none()

    project = None
    if task.project_id:
        proj_result = await db.execute(select(Project).where(Project.id == task.project_id))
        project = proj_result.scalar_one_or_none()

    parent = None
    if task.parent_id:
        parent_result = await db.execute(select(Task).where(Task.id == task.parent_id))
        parent = parent_result.scalar_one_or_none()

    children_result = await db.execute(select(Task).where(Task.parent_id == task.id))
    children = children_result.scalars().all()

    attachments_result = await db.execute(select(Attachment).where(Attachment.task_id == task.id))
    attachments = attachments_result.scalars().all()

    return TaskResponse(
        id=task.id,
        title=task.title,
        goal=task.goal,
        urgency=task.urgency,
        importance=task.importance,
        task_type=task.task_type,
        status=task.status,
        start_date=task.start_date,
        deadline=task.deadline,
        completion_time=task.completion_time,
        creator_id=task.creator_id,
        creator_name=creator.name if creator else None,
        responsible_id=task.responsible_id,
        responsible_name=responsible.name if responsible else None,
        project_id=task.project_id,
        project_name=project.name if project else None,
        parent_id=task.parent_id,
        parent_title=parent.title if parent else None,
        progress=task.progress,
        created_at=task.created_at,
        updated_at=task.updated_at,
        children=[TaskSimple(
            id=c.id, title=c.title, goal=c.goal, urgency=c.urgency,
            importance=c.importance, task_type=c.task_type, status=c.status,
            start_date=c.start_date, deadline=c.deadline, completion_time=c.completion_time,
            responsible_id=c.responsible_id,
            responsible_name=(await db.execute(select(User).where(User.id == c.responsible_id))).scalar_one_or_none().name if c.responsible_id else None,
            project_id=c.project_id,
            project_name=(await db.execute(select(Project).where(Project.id == c.project_id))).scalar_one_or_none().name if c.project_id else None,
            parent_id=c.parent_id, progress=c.progress, created_at=c.created_at, updated_at=c.updated_at
        ) for c in children] if include_children else [],
        attachments=[AttachmentResponse(
            id=a.id, task_id=a.task_id, filename=a.filename, filepath=a.filepath,
            uploaded_by=a.uploaded_by,
            uploader_name=(await db.execute(select(User).where(User.id == a.uploaded_by))).scalar_one_or_none().name if a.uploaded_by else None,
            uploaded_at=a.uploaded_at
        ) for a in attachments]
    )


@app.get("/")
async def root():
    return {"message": "Task Management System API"}


@app.post("/api/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.username == request.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(request.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )

    if user.status == "disabled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User account is disabled"
        )

    access_token = create_access_token(data={"sub": str(user.id)})
    user_resp = await user_to_response(user, db)

    return LoginResponse(access_token=access_token, user=user_resp)


@app.get("/api/auth/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await user_to_response(current_user, db)


@app.get("/api/users", response_model=List[UserResponse])
async def get_users(
    status: Optional[str] = None,
    project_id: Optional[int] = None,
    search: Optional[str] = None,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    query = select(User)
    if status:
        query = query.where(User.status == status)
    if search:
        query = query.where(or_(
            User.username.contains(search),
            User.name.contains(search),
            User.email.contains(search)
        ))
    if project_id:
        query = query.join(ProjectMember).where(ProjectMember.project_id == project_id)

    result = await db.execute(query)
    users = result.scalars().all()
    return [await user_to_response(u, db) for u in users]


@app.get("/api/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role != "admin" and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return await user_to_response(user, db)


@app.post("/api/users", response_model=UserResponse)
async def create_user(
    user_data: UserCreate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    # 检查用户名是否已存在
    existing = await db.execute(select(User).where(User.username == user_data.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="用户名已存在")

    user = User(
        username=user_data.username,
        password=get_password_hash(user_data.password),
        name=user_data.name,
        email=user_data.email,
        department=user_data.department,
        role=user_data.role,
        superior_id=user_data.superior_id,
        status=user_data.status
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return await user_to_response(user, db)


@app.put("/api/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_update: UserUpdate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    update_data = user_update.model_dump(exclude_unset=True)
    new_password = update_data.pop("new_password", None)

    for key, value in update_data.items():
        if value is not None:
            setattr(user, key, value)

    if new_password:
        user.password = get_password_hash(new_password)

    await db.commit()
    await db.refresh(user)
    return await user_to_response(user, db)


@app.get("/api/projects", response_model=List[ProjectResponse])
async def get_projects(
    status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Project).options(selectinload(Project.members).selectinload(ProjectMember.user))

    if current_user.role != "admin":
        query = query.where(
            or_(
                Project.creator_id == current_user.id,
                Project.id.in_(
                    select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
                )
            )
        )

    if status:
        query = query.where(Project.status == status)
    if start_date:
        query = query.where(Project.start_time >= start_date)
    if end_date:
        query = query.where(Project.end_time <= end_date)
    if search:
        query = query.where(Project.name.contains(search))

    result = await db.execute(query)
    projects = result.scalars().unique().all()

    responses = []
    for p in projects:
        member_list = []
        for m in p.members:
            member_list.append(ProjectMemberResponse(
                id=m.id,
                user_id=m.user_id,
                user_name=m.user.name if m.user else None,
                user_department=m.user.department if m.user else None
            ))
        responses.append(ProjectResponse(
            id=p.id,
            name=p.name,
            description=p.description,
            status=p.status,
            creator_id=p.creator_id,
            start_time=p.start_time,
            end_time=p.end_time,
            created_at=p.created_at,
            updated_at=p.updated_at,
            members=member_list
        ))
    return responses


@app.get("/api/projects/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Project).options(selectinload(Project.members).selectinload(ProjectMember.user))
        .where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if current_user.role != "admin" and project.creator_id != current_user.id:
        member_check = await db.execute(
            select(ProjectMember).where(
                and_(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
            )
        )
        if not member_check.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Access denied")

    member_list = []
    for m in project.members:
        member_list.append(ProjectMemberResponse(
            id=m.id,
            user_id=m.user_id,
            user_name=m.user.name if m.user else None,
            user_department=m.user.department if m.user else None
        ))
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        creator_id=project.creator_id,
        start_time=project.start_time,
        end_time=project.end_time,
        created_at=project.created_at,
        updated_at=project.updated_at,
        members=member_list
    )


@app.post("/api/projects", response_model=ProjectResponse)
async def create_project(
    project_data: ProjectCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    project = Project(
        name=project_data.name,
        description=project_data.description,
        status=project_data.status,
        creator_id=current_user.id,
        start_time=project_data.start_time,
        end_time=project_data.end_time
    )
    db.add(project)
    await db.flush()

    user_created = UserCreatedProject(user_id=current_user.id, project_id=project.id)
    db.add(user_created)

    for mid in project_data.member_ids:
        member = ProjectMember(project_id=project.id, user_id=mid)
        db.add(member)

    await db.commit()
    return await get_project(project.id, current_user, db)


@app.put("/api/projects/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    project_data: ProjectUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if current_user.role != "admin" and project.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    update_data = project_data.model_dump(exclude_unset=True)
    member_ids = update_data.pop("member_ids", None)

    for key, value in update_data.items():
        if value is not None:
            setattr(project, key, value)

    if member_ids is not None:
        await db.execute(
            select(ProjectMember).where(ProjectMember.project_id == project_id)
        )
        member_result = await db.execute(
            select(ProjectMember).where(ProjectMember.project_id == project_id)
        )
        existing_members = member_result.scalars().all()
        for m in existing_members:
            await db.delete(m)

        for mid in member_ids:
            member = ProjectMember(project_id=project_id, user_id=mid)
            db.add(member)

    await db.commit()
    return await get_project(project_id, current_user, db)


@app.delete("/api/projects/{project_id}")
async def delete_project(
    project_id: int,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    await db.delete(project)
    await db.commit()
    return {"message": "Project deleted"}


@app.get("/api/tasks", response_model=List[TaskSimple])
async def get_tasks(
    status: Optional[str] = None,
    task_type: Optional[str] = None,
    urgency: Optional[str] = None,
    importance: Optional[str] = None,
    responsible_id: Optional[int] = None,
    project_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Task).options()

    if current_user.role != "admin":
        query = query.where(
            or_(
                Task.creator_id == current_user.id,
                Task.responsible_id == current_user.id
            )
        )

    if status:
        query = query.where(Task.status == status)
    if task_type:
        query = query.where(Task.task_type == task_type)
    if urgency:
        query = query.where(Task.urgency == urgency)
    if importance:
        query = query.where(Task.importance == importance)
    if responsible_id:
        query = query.where(Task.responsible_id == responsible_id)
    if project_id:
        query = query.where(Task.project_id == project_id)

    if start_date and end_date:
        date_filter = or_(
            and_(
                Task.status == 'completed',
                or_(
                    and_(Task.created_at >= start_date, Task.created_at <= end_date),
                    and_(Task.completion_time >= start_date, Task.completion_time <= end_date),
                    and_(Task.created_at <= start_date, Task.completion_time >= end_date)
                )
            ),
            and_(
                Task.status != 'completed',
                or_(
                    and_(Task.created_at >= start_date, Task.created_at <= end_date),
                    and_(Task.created_at <= start_date, now_aware() >= start_date)
                )
            )
        )
        query = query.where(date_filter)
    elif start_date:
        query = query.where(Task.created_at >= start_date)

    result = await db.execute(query)
    tasks = result.scalars().all()

    task_responses = []
    for t in tasks:
        resp_result = await db.execute(select(User).where(User.id == t.responsible_id)) if t.responsible_id else None
        resp_user = resp_result.scalar_one_or_none() if resp_result else None
        resp_name = resp_user.name if resp_user else None

        proj_result = await db.execute(select(Project).where(Project.id == t.project_id)) if t.project_id else None
        proj = proj_result.scalar_one_or_none() if proj_result else None
        proj_name = proj.name if proj else None

        task_responses.append(TaskSimple(
            id=t.id, title=t.title, goal=t.goal, urgency=t.urgency,
            importance=t.importance, task_type=t.task_type, status=t.status,
            start_date=t.start_date, deadline=t.deadline, completion_time=t.completion_time,
            responsible_id=t.responsible_id, responsible_name=resp_name, project_id=t.project_id,
            project_name=proj_name, parent_id=t.parent_id,
            progress=t.progress, created_at=t.created_at, updated_at=t.updated_at
        ))
    return task_responses


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return await task_to_response(task, db)


@app.post("/api/tasks", response_model=TaskResponse)
async def create_task(
    task_data: TaskCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    deadline_dt = parse_datetime_tz(task_data.deadline)
    start_date_dt = parse_datetime_tz(task_data.start_date) if task_data.start_date else now_local()
    task = Task(
        title=task_data.title,
        goal=task_data.goal,
        urgency=task_data.urgency,
        importance=task_data.importance,
        task_type=task_data.task_type,
        status='not_started',
        start_date=start_date_dt,
        deadline=deadline_dt,
        creator_id=current_user.id,
        responsible_id=task_data.responsible_id if task_data.responsible_id else None,
        project_id=task_data.project_id if task_data.project_id else None,
        parent_id=task_data.parent_id if task_data.parent_id else None,
        progress=0
    )
    db.add(task)
    await db.flush()

    activity = TaskActivity(
        task_id=task.id,
        user_id=current_user.id,
        content=f"创建了任务",
        activity_type="progress"
    )
    db.add(activity)

    for milestone in task_data.milestones:
        milestone_deadline = parse_datetime_tz(milestone.deadline)
        child_task = Task(
            title=milestone.title,
            goal=milestone.goal,
            urgency=task_data.urgency,
            importance=task_data.importance,
            task_type=task_data.task_type,
            status='not_started',
            start_date=start_date_dt,
            deadline=milestone_deadline,
            creator_id=current_user.id,
            responsible_id=milestone.responsible_id if milestone.responsible_id else None,
            project_id=task_data.project_id if task_data.project_id else None,
            parent_id=task.id,
            progress=0
        )
        db.add(child_task)

    await db.commit()
    await db.refresh(task)

    return TaskResponse(
        id=task.id,
        title=task.title,
        goal=task.goal,
        urgency=task.urgency,
        importance=task.importance,
        task_type=task.task_type,
        status=task.status,
        start_date=task.start_date,
        deadline=task.deadline,
        completion_time=task.completion_time,
        creator_id=task.creator_id,
        creator_name=current_user.name,
        responsible_id=task.responsible_id,
        responsible_name=None,
        project_id=task.project_id,
        project_name=None,
        parent_id=task.parent_id,
        parent_title=None,
        progress=task.progress,
        created_at=task.created_at,
        updated_at=task.updated_at,
        children=[],
        attachments=[]
    )


@app.put("/api/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    task_data: TaskUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    old_values = {}
    update_data = task_data.model_dump(exclude_unset=True)

    # 保存原始值用于动态记录
    original_status = task.status
    original_progress = task.progress

    # 检查状态和进度的联动更新
    if 'status' in update_data and update_data['status'] == 'completed' and task.progress != 100:
        old_values['progress'] = task.progress
        task.progress = 100
    elif 'progress' in update_data and update_data['progress'] == 100 and task.status != 'completed':
        old_values['status'] = task.status
        task.status = 'completed'
        if not task.completion_time:
            task.completion_time = now_aware()

    for key, value in update_data.items():
        if value is not None:
            old_value = getattr(task, key)
            if old_value != value:
                old_values[key] = old_value
            setattr(task, key, value)

    if old_values and task.status == 'completed' and not task.completion_time:
        task.completion_time = now_aware()

    change_desc = []
    field_names = {
        'title': '标题', 'goal': '目标', 'urgency': '紧急程度', 'importance': '重要程度',
        'task_type': '任务类型', 'status': '任务状态', 'start_date': '开始时间', 'deadline': '截止时间',
        'responsible_id': '责任人', 'project_id': '归属项目', 'parent_id': '父任务', 'progress': '进度'
    }
    
    # 处理联动更新的情况
    if 'status' in update_data and update_data['status'] == 'completed' and original_progress != 100:
        # 状态变为已完成时，进度自动变为100
        display_key = field_names.get('progress', 'progress')
        old_display = original_progress
        new_display = 100
        change_desc.append(f"{display_key}: {old_display} → {new_display}")
    elif 'progress' in update_data and update_data['progress'] == 100 and original_status != 'completed':
        # 进度变为100时，状态自动变为已完成
        display_key = field_names.get('status', 'status')
        old_display = original_status.value if hasattr(original_status, 'value') else original_status
        new_display = 'completed'
        change_desc.append(f"{display_key}: {old_display} → {new_display}")
    
    # 处理其他字段的更新
    for key, old_val in old_values.items():
        # 跳过已经在联动更新中处理过的字段
        if ('status' in update_data and update_data['status'] == 'completed' and key == 'progress'):
            continue
        if ('progress' in update_data and update_data['progress'] == 100 and key == 'status'):
            continue
            
        display_key = field_names.get(key, key)
        old_display = 'None' if old_val is None else old_val
        new_val = getattr(task, key)
        new_display = 'None' if new_val is None else new_val
        
        if hasattr(old_display, 'value'):
            old_display = old_display.value
        if hasattr(new_display, 'value'):
            new_display = new_display.value
            
        change_desc.append(f"{display_key}: {old_display} → {new_display}")

    # 前端会处理任务动态的创建，后端不再创建
    # if change_desc:
    #     activity = TaskActivity(
    #         task_id=task.id,
    #         user_id=current_user.id,
    #         content="; ".join(change_desc),
    #         activity_type="change"
    #     )
    #     db.add(activity)

    await db.commit()
    await db.refresh(task)
    return await task_to_response(task, db)


@app.delete("/api/tasks/{task_id}")
async def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if current_user.role != "admin" and task.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    await db.delete(task)
    await db.commit()
    return {"message": "Task deleted"}


class TaskImportData(BaseModel):
    title: str
    goal: str
    urgency: str = "normal"
    importance: str = "normal"
    task_type: str = "special"
    start_date: Optional[str] = None
    deadline: Optional[str] = None
    responsible_name: Optional[str] = None
    project_name: Optional[str] = None


class TaskImportRequest(BaseModel):
    tasks: List[TaskImportData]


class TaskImportResponse(BaseModel):
    imported_count: int
    failed_count: int
    errors: List[str] = []


@app.post("/api/tasks/import", response_model=TaskImportResponse)
async def import_tasks(
    import_data: TaskImportRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    imported_count = 0
    failed_count = 0
    errors = []

    users_result = await db.execute(select(User))
    all_users = users_result.scalars().all()
    users_by_name = {u.name: u for u in all_users}

    projects_result = await db.execute(select(Project))
    all_projects = projects_result.scalars().all()
    projects_by_name = {p.name: p for p in all_projects}

    for idx, task_data in enumerate(import_data.tasks):
        try:
            if not task_data.title or not task_data.goal:
                failed_count += 1
                errors.append(f"\u7b2c {idx + 1} \u884c: \u4efb\u52a1\u6807\u9898\u6216\u76ee\u6807\u4e0d\u80fd\u4e3a\u7a7a")
                continue

            deadline_dt = parse_datetime_tz(task_data.deadline)
            start_date_dt = parse_datetime_tz(task_data.start_date) if task_data.start_date else now_local()

            responsible_id = None
            if task_data.responsible_name:
                user = users_by_name.get(task_data.responsible_name)
                if user:
                    responsible_id = user.id
                else:
                    errors.append(f"\u7b2c {idx + 1} \u884c: \u627e\u4e0d\u5230\u8d44\u4efb\u4eba '{task_data.responsible_name}'")
                    failed_count += 1
                    continue

            project_id = None
            if task_data.project_name:
                project = projects_by_name.get(task_data.project_name)
                if project:
                    project_id = project.id
                else:
                    errors.append(f"\u7b2c {idx + 1} \u884c: \u627e\u4e0d\u5230\u9879\u76ee '{task_data.project_name}'")
                    failed_count += 1
                    continue

            task = Task(
                title=task_data.title,
                goal=task_data.goal,
                urgency=task_data.urgency if task_data.urgency in ['urgent', 'normal'] else 'normal',
                importance=task_data.importance if task_data.importance in ['important', 'normal'] else 'normal',
                task_type=task_data.task_type if task_data.task_type in ['consult', 'service', 'maintain', 'special'] else 'special',
                status='not_started',
                start_date=start_date_dt,
                deadline=deadline_dt,
                creator_id=current_user.id,
                responsible_id=responsible_id,
                project_id=project_id,
                progress=0
            )
            db.add(task)
            await db.flush()

            activity = TaskActivity(
                task_id=task.id,
                user_id=current_user.id,
                content="\u6279\u91cf\u5bfc\u5165\u521b\u5efa\u4efb\u52a1",
                activity_type="progress"
            )
            db.add(activity)

            imported_count += 1
        except Exception as e:
            failed_count += 1
            errors.append(f"\u7b2c {idx + 1} \u884c: {str(e)}")

    await db.commit()

    return TaskImportResponse(
        imported_count=imported_count,
        failed_count=failed_count,
        errors=errors[:10]
    )


@app.get("/api/tasks/{task_id}/activities", response_model=List[TaskActivityResponse])
async def get_task_activities(
    task_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    task_result = await db.execute(select(Task).where(Task.id == task_id))
    task = task_result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task_ids = [task_id]
    children_result = await db.execute(select(Task).where(Task.parent_id == task_id))
    children = children_result.scalars().all()
    task_ids.extend([c.id for c in children])

    result = await db.execute(
        select(TaskActivity)
        .where(TaskActivity.task_id.in_(task_ids))
        .order_by(TaskActivity.created_at.desc())
    )
    activities = result.scalars().all()

    responses = []
    for a in activities:
        user_result = await db.execute(select(User).where(User.id == a.user_id))
        user = user_result.scalar_one_or_none()
        task_result = await db.execute(select(Task).where(Task.id == a.task_id))
        task = task_result.scalar_one_or_none()
        responses.append(TaskActivityResponse(
            id=a.id,
            task_id=a.task_id,
            user_id=a.user_id,
            user_name=user.name if user else None,
            task_name=task.title if task else None,
            content=a.content,
            activity_type=a.activity_type,
            created_at=a.created_at
        ))
    return responses


@app.post("/api/tasks/{task_id}/activities", response_model=TaskActivityResponse)
async def add_task_activity(
    task_id: int,
    activity_data: TaskActivityCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    activity = TaskActivity(
        task_id=task_id,
        user_id=current_user.id,
        content=activity_data.content,
        activity_type=activity_data.activity_type
    )
    db.add(activity)
    await db.commit()
    await db.refresh(activity)

    return TaskActivityResponse(
        id=activity.id,
        task_id=activity.task_id,
        user_id=activity.user_id,
        user_name=current_user.name,
        content=activity.content,
        activity_type=activity.activity_type,
        created_at=activity.created_at
    )


@app.post("/api/tasks/{task_id}/attachments", response_model=AttachmentResponse)
async def upload_attachment(
    task_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    async with aiofiles.open(filepath, 'wb') as f:
        content = await file.read()
        await f.write(content)

    attachment = Attachment(
        task_id=task_id,
        filename=file.filename,
        filepath=f"/uploads/{filename}",
        uploaded_by=current_user.id
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)

    return AttachmentResponse(
        id=attachment.id,
        task_id=attachment.task_id,
        filename=attachment.filename,
        filepath=attachment.filepath,
        uploaded_by=attachment.uploaded_by,
        uploader_name=current_user.name,
        uploaded_at=attachment.uploaded_at
    )


@app.delete("/api/attachments/{attachment_id}")
async def delete_attachment(
    attachment_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Attachment).where(Attachment.id == attachment_id))
    attachment = result.scalar_one_or_none()
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    filepath = os.path.join(UPLOAD_DIR, attachment.filepath.replace("/uploads/", ""))
    if os.path.exists(filepath):
        os.remove(filepath)

    await db.delete(attachment)
    await db.commit()
    return {"message": "Attachment deleted"}


@app.get("/api/settings/profile", response_model=UserResponse)
async def get_profile(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await user_to_response(current_user, db)


@app.put("/api/settings/profile", response_model=UserResponse)
async def update_profile(
    profile_data: ProfileUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    update_data = profile_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if value is not None:
            setattr(current_user, key, value)

    await db.commit()
    await db.refresh(current_user)
    return await user_to_response(current_user, db)


@app.put("/api/settings/password")
async def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    if not verify_password(password_data.old_password, current_user.password):
        raise HTTPException(status_code=400, detail="Old password is incorrect")

    if password_data.new_password != password_data.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    current_user.password = get_password_hash(password_data.new_password)
    await db.commit()
    return {"message": "Password changed successfully"}


@app.put("/api/settings/notifications", response_model=UserResponse)
async def update_notifications(
    settings_data: NotificationSettings,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    current_user.notification_inapp = settings_data.notification_inapp
    current_user.notification_email = settings_data.notification_email
    await db.commit()
    await db.refresh(current_user)
    return await user_to_response(current_user, db)


@app.get("/api/subordinates", response_model=List[UserResponse])
async def get_subordinates(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(User).where(User.superior_id == current_user.id))
    subordinates = result.scalars().all()
    return [await user_to_response(s, db) for s in subordinates]


@app.get("/api/project-members/{project_id}", response_model=List[UserResponse])
async def get_project_members(
    project_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(User).join(ProjectMember).where(ProjectMember.project_id == project_id)
    )
    members = result.scalars().all()
    return [await user_to_response(m, db) for m in members]


@app.get("/api/work-summary")
async def get_work_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    from datetime import timedelta, datetime as dt
    import pytz
    
    local_tz = pytz.timezone('Asia/Shanghai')
    end_datetime = datetime.combine(end_date, datetime.max.time())
    end_datetime = local_tz.localize(end_datetime) if end_datetime.tzinfo is None else end_datetime
    
    start_datetime = datetime.combine(start_date, datetime.min.time())
    start_datetime = local_tz.localize(start_datetime) if start_datetime.tzinfo is None else start_datetime
    
    query = select(TaskActivity).join(Task).where(
        and_(
            TaskActivity.created_at >= start_datetime,
            TaskActivity.created_at <= end_datetime
        )
    )

    if current_user.role != "admin":
        query = query.where(
            or_(
                Task.creator_id == current_user.id,
                Task.responsible_id == current_user.id
            )
        )

    result = await db.execute(query.order_by(Task.id, TaskActivity.created_at))
    activities = result.scalars().all()

    debug_info = {
        'total_activities': len(activities),
        'progress_count': 0,
        'change_count': 0,
        'start_matched': 0,
        'end_matched': 0
    }

    tasks_summary = {}
    for activity in activities:
        task_result = await db.execute(select(Task).where(Task.id == activity.task_id))
        task = task_result.scalar_one_or_none()
        
        if not task:
            continue
            
        if task.id not in tasks_summary:
            tasks_summary[task.id] = {
                'task_title': task.title,
                'task_goal': task.goal,
                'activities': [],
                'execution_time_minutes': 0,
                'execution_segments': []
            }
        
        user_result = await db.execute(select(User).where(User.id == activity.user_id))
        user = user_result.scalar_one_or_none()
        
        if activity.activity_type == 'progress':
            debug_info['progress_count'] += 1
            tasks_summary[task.id]['activities'].append({
                'content': activity.content,
                'user_name': user.name if user else None,
                'created_at': activity.created_at
            })
        elif activity.activity_type == 'change':
            debug_info['change_count'] += 1
            content = activity.content or ''
            if '→ 执行中' in content:
                debug_info['start_matched'] += 1
                tasks_summary[task.id]['execution_segments'].append({
                    'type': 'start',
                    'time': activity.created_at.isoformat() if activity.created_at else None
                })
            elif '执行中 →' in content:
                debug_info['end_matched'] += 1
                tasks_summary[task.id]['execution_segments'].append({
                    'type': 'end',
                    'time': activity.created_at.isoformat() if activity.created_at else None
                })

    summary_list = []
    for task_id, data in tasks_summary.items():
        total_minutes = 0
        start_time = None
        
        for seg in sorted(data['execution_segments'], key=lambda x: x['time'] if x['time'] else ''):
            if seg['type'] == 'start':
                start_time = seg['time']
            elif seg['type'] == 'end' and start_time is not None:
                from datetime import datetime as dt
                start_dt = dt.fromisoformat(start_time.replace('Z', '+00:00'))
                end_dt = dt.fromisoformat(seg['time'].replace('Z', '+00:00'))
                delta = end_dt - start_dt
                total_minutes += int(delta.total_seconds() / 60)
                start_time = None
        
        summary_list.append({
            'task_title': data['task_title'],
            'task_goal': data['task_goal'],
            'activities': data['activities'],
            'execution_time_minutes': total_minutes,
            'execution_segments': data['execution_segments'],
            '_debug': debug_info
        })

    return summary_list


@app.get("/api/kanban/stats")
async def get_kanban_stats(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Task)
    if current_user.role != "admin":
        query = query.where(or_(Task.creator_id == current_user.id, Task.responsible_id == current_user.id))

    result = await db.execute(query)
    tasks = result.scalars().all()

    stats = {
        "by_status": {},
        "by_type": {},
        "by_urgency": {},
        "by_importance": {}
    }

    for task in tasks:
        stats["by_status"][task.status] = stats["by_status"].get(task.status, 0) + 1
        stats["by_type"][task.task_type] = stats["by_type"].get(task.task_type, 0) + 1
        stats["by_urgency"][task.urgency] = stats["by_urgency"].get(task.urgency, 0) + 1
        stats["by_importance"][task.importance] = stats["by_importance"].get(task.importance, 0) + 1

    return stats


def get_html_content(filename: str) -> str:
    html_path = Path(__file__).parent / "templates" / filename
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    return ""


@app.get("/", response_class=HTMLResponse)
async def root():
    return get_html_content("index.html")


@app.get("/login.html", response_class=HTMLResponse)
async def login_page():
    return get_html_content("login.html")


@app.get("/kanban.html", response_class=HTMLResponse)
async def kanban_page():
    return get_html_content("kanban.html")


@app.get("/task-list.html", response_class=HTMLResponse)
async def task_list_page():
    return get_html_content("task-list.html")


@app.get("/task-detail.html", response_class=HTMLResponse)
async def task_detail_page():
    return get_html_content("task-detail.html")


@app.get("/task-new.html", response_class=HTMLResponse)
async def task_new_page():
    return get_html_content("task-new.html")


@app.get("/task-import.html", response_class=HTMLResponse)
async def task_import_page():
    return get_html_content("task-import.html")


@app.get("/work-summary.html", response_class=HTMLResponse)
async def work_summary_page():
    return get_html_content("work-summary.html")


@app.get("/projects.html", response_class=HTMLResponse)
async def projects_page():
    return get_html_content("projects.html")


@app.get("/users.html", response_class=HTMLResponse)
async def users_page():
    return get_html_content("users.html")


@app.get("/settings.html", response_class=HTMLResponse)
async def settings_page():
    return get_html_content("settings.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
