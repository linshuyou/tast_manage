import asyncio
from sqlalchemy import text
from models import async_session, engine, init_db, User, Project, Task, UserCreatedProject, ProjectMember
from auth import get_password_hash
from datetime import date, timedelta
from config import now_aware


async def create_database():
    from config import settings

    temp_url = settings.DATABASE_URL.rsplit('/', 1)[0]
    from sqlalchemy.ext.asyncio import create_async_engine
    temp_engine = create_async_engine(temp_url, echo=True)

    async with temp_engine.begin() as conn:
        await conn.execute(text("CREATE DATABASE IF NOT EXISTS task_management CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))

    await temp_engine.dispose()
    print("Database created successfully")


async def init_default_data():
    await init_db()

    async with async_session() as db:
        result = await db.execute(text("SELECT COUNT(*) FROM users"))
        count = result.scalar()

        if count == 0:
            admin_user = User(
                username="admin",
                password=get_password_hash("admin123"),
                name="系统管理员",
                email="admin@example.com",
                department="管理部",
                role="admin",
                status="normal"
            )
            db.add(admin_user)
            await db.flush()

            test_user = User(
                username="user01",
                password=get_password_hash("user123"),
                name="张三",
                email="zhangsan@example.com",
                department="技术部",
                role="user",
                superior_id=1,
                status="normal"
            )
            db.add(test_user)

            test_user2 = User(
                username="user02",
                password=get_password_hash("user123"),
                name="李四",
                email="lisi@example.com",
                department="市场部",
                role="user",
                superior_id=1,
                status="normal"
            )
            db.add(test_user2)

            project1 = Project(
                name="企业管理系统开发",
                description="开发一套企业管理系统",
                status="ongoing",
                creator_id=1,
                start_time=date.today(),
                end_time=date.today() + timedelta(days=90)
            )
            db.add(project1)
            await db.flush()

            user_created = UserCreatedProject(user_id=1, project_id=project1.id)
            db.add(user_created)

            member1 = ProjectMember(project_id=project1.id, user_id=2)
            member2 = ProjectMember(project_id=project1.id, user_id=3)
            db.add(member1)
            db.add(member2)

            parent_task = Task(
                title="企业管理系统 - 需求分析",
                goal="完成系统需求分析报告",
                urgency="normal",
                importance="important",
                task_type="special",
                status="in_progress",
                start_date=now_aware(),
                deadline=now_aware() + timedelta(days=30),
                creator_id=1,
                responsible_id=2,
                project_id=project1.id,
                progress=30
            )
            db.add(parent_task)
            await db.flush()

            child_task1 = Task(
                title="用户需求调研",
                goal="调研各部门用户需求",
                urgency="normal",
                importance="important",
                task_type="special",
                status="completed",
                start_date=now_aware() - timedelta(days=10),
                deadline=now_aware() + timedelta(days=15),
                creator_id=1,
                responsible_id=2,
                project_id=project1.id,
                parent_id=parent_task.id,
                progress=100,
                completion_time=now_aware() - timedelta(days=5)
            )
            child_task2 = Task(
                title="需求文档编写",
                goal="编写需求规格说明书",
                urgency="urgent",
                importance="important",
                task_type="special",
                status="in_progress",
                start_date=now_aware() - timedelta(days=5),
                deadline=now_aware() + timedelta(days=10),
                creator_id=1,
                responsible_id=2,
                project_id=project1.id,
                parent_id=parent_task.id,
                progress=50
            )
            db.add(child_task1)
            db.add(child_task2)

            await db.commit()
            print("Default data initialized successfully")
        else:
            print("Data already exists, skipping initialization")


async def main():
    await create_database()
    await init_default_data()


if __name__ == "__main__":
    asyncio.run(main())
