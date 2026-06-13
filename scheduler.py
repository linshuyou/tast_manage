from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from models import Task, async_session
from datetime import timedelta
from config import now_aware

scheduler = AsyncIOScheduler()


async def update_task_urgency():
    async with async_session() as db:
        try:
            threshold = now_aware() + timedelta(hours=24)
            result = await db.execute(
                select(Task).where(
                    and_(
                        Task.urgency == 'normal',
                        Task.deadline <= threshold,
                        Task.deadline > now_aware(),
                        Task.status != 'completed'
                    )
                )
            )
            tasks = result.scalars().all()

            for task in tasks:
                task.urgency = 'urgent'

            await db.commit()
            print(f"Updated urgency for {len(tasks)} tasks")
        except Exception as e:
            print(f"Error updating urgency: {e}")
            await db.rollback()


def start_scheduler():
    scheduler.add_job(update_task_urgency, 'interval', hours=1)
    scheduler.start()
    print("Scheduler started - urgency check runs every hour")


def stop_scheduler():
    scheduler.shutdown()
