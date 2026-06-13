from sqlalchemy import Column, Integer, String, Text, Enum, DateTime, Boolean, ForeignKey, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from config import settings
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
    name = Column(String(50), nullable=False)
    email = Column(String(100))
    department = Column(String(100))
    role = Column(Enum('admin', 'user'), default='user', nullable=False)
    superior_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    status = Column(Enum('normal', 'disabled'), default='normal', nullable=False)
    notification_inapp = Column(Boolean, default=True)
    notification_email = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    superior = relationship("User", remote_side=[id], backref="subordinates")
    created_projects = relationship("Project", back_populates="creator", foreign_keys="Project.creator_id")
    assigned_tasks = relationship("Task", back_populates="responsible", foreign_keys="Task.responsible_id")
    created_tasks = relationship("Task", back_populates="creator", foreign_keys="Task.creator_id")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    status = Column(Enum('ongoing', 'ended', 'disabled'), default='ongoing', nullable=False)
    creator_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    start_time = Column(Date)
    end_time = Column(Date)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    creator = relationship("User", back_populates="created_projects", foreign_keys=[creator_id])
    members = relationship("ProjectMember", back_populates="project")


class ProjectMember(Base):
    __tablename__ = "project_members"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    joined_at = Column(DateTime, server_default=func.now())

    project = relationship("Project", back_populates="members")
    user = relationship("User")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    goal = Column(Text, nullable=False)
    urgency = Column(Enum('urgent', 'normal'), default='normal', nullable=False)
    importance = Column(Enum('important', 'normal'), default='normal', nullable=False)
    task_type = Column(Enum('consult', 'service', 'maintain', 'special'), default='special', nullable=False)
    status = Column(Enum('pending', 'not_started', 'in_progress', 'suspended', 'completed'), default='not_started', nullable=False)
    start_date = Column(DateTime, nullable=True)
    deadline = Column(DateTime)
    completion_time = Column(DateTime, nullable=True)
    creator_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    responsible_id = Column(Integer, ForeignKey('users.id'), nullable=True)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=True)
    parent_id = Column(Integer, ForeignKey('tasks.id'), nullable=True)
    progress = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    creator = relationship("User", back_populates="created_tasks", foreign_keys=[creator_id])
    responsible = relationship("User", back_populates="assigned_tasks", foreign_keys=[responsible_id])
    project = relationship("Project")
    parent = relationship("Task", remote_side=[id], backref="children")
    attachments = relationship("Attachment", back_populates="task")
    activities = relationship("TaskActivity", back_populates="task", order_by="desc(TaskActivity.created_at)")


class TaskActivity(Base):
    __tablename__ = "task_activities"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey('tasks.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    content = Column(Text, nullable=False)
    activity_type = Column(Enum('change', 'progress'), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    task = relationship("Task", back_populates="activities")
    user = relationship("User")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey('tasks.id'), nullable=False)
    filename = Column(String(255), nullable=False)
    filepath = Column(String(500), nullable=False)
    uploaded_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    uploaded_at = Column(DateTime, server_default=func.now())

    task = relationship("Task", back_populates="attachments")
    uploader = relationship("User")


class UserCreatedProject(Base):
    __tablename__ = "user_created_projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)

    user = relationship("User")
    project = relationship("Project")


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
