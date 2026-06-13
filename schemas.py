from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime, date
from enum import Enum


class UserRole(str, Enum):
    admin = "admin"
    user = "user"


class UserStatus(str, Enum):
    normal = "normal"
    disabled = "disabled"


class ProjectStatus(str, Enum):
    ongoing = "ongoing"
    ended = "ended"
    disabled = "disabled"


class TaskStatus(str, Enum):
    pending = "pending"
    not_started = "not_started"
    in_progress = "in_progress"
    suspended = "suspended"
    completed = "completed"


class TaskType(str, Enum):
    consult = "consult"
    service = "service"
    maintain = "maintain"
    special = "special"


class Urgency(str, Enum):
    urgent = "urgent"
    normal = "normal"


class Importance(str, Enum):
    important = "important"
    normal = "normal"


class ActivityType(str, Enum):
    change = "change"
    progress = "progress"


class UserBase(BaseModel):
    username: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    role: Optional[UserRole] = None
    superior_id: Optional[int] = None
    status: Optional[UserStatus] = None
    notification_inapp: Optional[bool] = None
    notification_email: Optional[bool] = None


class UserCreate(BaseModel):
    username: str
    password: str
    name: str
    email: Optional[str] = None
    department: Optional[str] = None
    role: UserRole = UserRole.user
    superior_id: Optional[int] = None
    status: UserStatus = UserStatus.normal


class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    role: Optional[UserRole] = None
    superior_id: Optional[int] = None
    status: Optional[UserStatus] = None
    new_password: Optional[str] = None


class UserResponse(UserBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_projects: List["ProjectSimple"] = []
    participated_projects: List["ProjectSimple"] = []

    class Config:
        from_attributes = True


class ProjectSimple(BaseModel):
    id: int
    name: str
    status: ProjectStatus

    class Config:
        from_attributes = True


class ProjectBase(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    start_time: Optional[date] = None
    end_time: Optional[date] = None


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    status: ProjectStatus = ProjectStatus.ongoing
    start_time: Optional[date] = None
    end_time: Optional[date] = None
    member_ids: List[int] = []


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    start_time: Optional[date] = None
    end_time: Optional[date] = None
    creator_id: Optional[int] = None
    member_ids: Optional[List[int]] = None


class ProjectResponse(ProjectBase):
    id: int
    creator_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    members: List["ProjectMemberResponse"] = []

    class Config:
        from_attributes = True


class ProjectMemberResponse(BaseModel):
    id: int
    user_id: int
    user_name: Optional[str] = None
    user_department: Optional[str] = None

    class Config:
        from_attributes = True


class TaskBase(BaseModel):
    title: Optional[str] = None
    goal: Optional[str] = None
    urgency: Optional[Urgency] = None
    importance: Optional[Importance] = None
    task_type: Optional[TaskType] = None
    status: Optional[TaskStatus] = None
    start_date: Optional[datetime] = None
    deadline: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    responsible_id: Optional[int] = None
    project_id: Optional[int] = None
    parent_id: Optional[int] = None
    progress: Optional[int] = None


class TaskCreate(BaseModel):
    title: str
    goal: str
    urgency: Urgency = Urgency.normal
    importance: Importance = Importance.normal
    task_type: TaskType = TaskType.special
    start_date: Optional[datetime] = None
    deadline: Optional[datetime] = None
    responsible_id: Optional[int] = None
    project_id: Optional[int] = None
    parent_id: Optional[int] = None
    milestones: List["MilestoneCreate"] = []


class MilestoneCreate(BaseModel):
    title: str
    goal: str
    deadline: Optional[datetime] = None
    responsible_id: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    goal: Optional[str] = None
    urgency: Optional[Urgency] = None
    importance: Optional[Importance] = None
    task_type: Optional[TaskType] = None
    status: Optional[TaskStatus] = None
    start_date: Optional[datetime] = None
    deadline: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    responsible_id: Optional[int] = None
    project_id: Optional[int] = None
    parent_id: Optional[int] = None
    progress: Optional[int] = None


class TaskResponse(TaskBase):
    id: int
    creator_id: int
    creator_name: Optional[str] = None
    responsible_name: Optional[str] = None
    project_name: Optional[str] = None
    parent_id: Optional[int] = None
    parent_title: Optional[str] = None
    completion_time: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    children: List["TaskSimple"] = []
    attachments: List["AttachmentResponse"] = []

    class Config:
        from_attributes = True


class TaskSimple(BaseModel):
    id: int
    title: str
    goal: str
    urgency: Urgency
    importance: Importance
    task_type: TaskType
    status: TaskStatus
    start_date: Optional[datetime] = None
    deadline: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    responsible_id: Optional[int] = None
    responsible_name: Optional[str] = None
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    parent_id: Optional[int] = None
    progress: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TaskActivityCreate(BaseModel):
    content: str
    activity_type: ActivityType


class TaskActivityResponse(BaseModel):
    id: int
    task_id: int
    user_id: int
    user_name: Optional[str] = None
    task_name: Optional[str] = None
    content: str
    activity_type: ActivityType
    created_at: datetime

    class Config:
        from_attributes = True


class AttachmentResponse(BaseModel):
    id: int
    task_id: int
    filename: str
    filepath: str
    uploaded_by: int
    uploader_name: Optional[str] = None
    uploaded_at: datetime

    class Config:
        from_attributes = True


class PasswordChange(BaseModel):
    old_password: str
    new_password: str
    confirm_password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None


class NotificationSettings(BaseModel):
    notification_inapp: bool
    notification_email: bool


UserResponse.model_rebuild()
TaskResponse.model_rebuild()
TaskCreate.model_rebuild()
