"""
demo_migration_a.py - Initial Schema & Data

Sets up the initial database schema and populates it with sample data.
This represents Version 1 of our application.

Schema V1:
- users: id, name, email, created_at
- posts: id, user_id, title, content, created_at
"""

import asyncio
from datetime import datetime
from otpylib_dbrepo import repo, schema, fields, query
from otpylib import process, supervisor
from otpylib.runtime import set_runtime
from otpylib.runtime.backends.asyncio_backend.backend import AsyncIOBackend
import otpylib_config
from otpylib_config.data import ConfigSpec, ConfigSource, CONFIG_SUP
from otpylib_config.lifecycle import ConfigSupervisor
import aiosqlite


# =============================================================================
# Schema V1 - Initial Version
# =============================================================================

class User(metaclass=schema.Schema, tablename="users"):
    """User schema - Version 1"""
    id = fields.Integer(primary_key=True, auto_increment=True)
    name = fields.String(max_length=100, required=True)
    email = fields.String(max_length=255, required=True, unique=True)
    created_at = fields.DateTime(auto_now_add=True)


class Post(metaclass=schema.Schema, tablename="posts"):
    """Post schema - Version 1"""
    id = fields.Integer(primary_key=True, auto_increment=True)
    user_id = fields.Integer(required=True)
    title = fields.String(max_length=200, required=True)
    content = fields.Text()
    created_at = fields.DateTime(auto_now_add=True)


# =============================================================================
# Repository
# =============================================================================

MainRepo = repo.Repo(
    otp_app="migration_demo",
    config_path="migration_demo.MainRepo",
    name="MainRepo"
)


# =============================================================================
# Database Setup
# =============================================================================

async def setup_config():
    await otpylib_config.Config.put("db.repo.adapter", "sqlite")
    await otpylib_config.Config.put("db.repo.database", "migration_demo.db")
    await otpylib_config.Config.put("db.repo.pool_name", "main_pool")
    await otpylib_config.Config.put("db.repo.pool_size", 5)
    await otpylib_config.Config.put("db.repo.max_overflow", 2)


async def create_initial_schema():
    """Create the initial database schema (Version 1)"""
    print("\n" + "="*70)
    print("CREATING INITIAL SCHEMA (V1)")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Drop existing tables if any
        await db.execute("DROP TABLE IF EXISTS posts")
        await db.execute("DROP TABLE IF EXISTS users")
        await db.execute("DROP TABLE IF EXISTS schema_migrations")
        
        # Create users table (V1 - simple schema)
        await db.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
        """)
        print("✓ Created 'users' table")
        print("  - Fields: id, name, email, created_at")
        
        # Create posts table (V1 - simple schema)
        await db.execute("""
            CREATE TABLE posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
        """)
        print("✓ Created 'posts' table")
        print("  - Fields: id, user_id, title, content, created_at")
        
        # Create schema_migrations table to track versions
        await db.execute("""
            CREATE TABLE schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL
            )
        """)
        print("✓ Created 'schema_migrations' tracking table")
        
        # Record this as version 1
        await db.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            ("v1_initial", datetime.now().isoformat())
        )
        
        await db.commit()
    
    print("\n✓ Schema Version 1 created successfully")


async def populate_initial_data():
    """Populate the database with sample data"""
    print("\n" + "="*70)
    print("POPULATING INITIAL DATA")
    print("="*70)
    
    # Create users
    users_data = [
        {'name': 'Alice Johnson', 'email': 'alice@example.com', 'created_at': datetime.now()},
        {'name': 'Bob Smith', 'email': 'bob@example.com', 'created_at': datetime.now()},
        {'name': 'Carol Davis', 'email': 'carol@example.com', 'created_at': datetime.now()},
    ]
    
    users = []
    for user_data in users_data:
        changeset = User.changeset(user_data)
        if changeset.valid:
            user = await MainRepo.insert(changeset)
            users.append(user)
            print(f"✓ Created user: {user.name} ({user.email})")
    
    # Create posts
    posts_data = [
        {'user_id': 1, 'title': 'Hello World', 'content': 'My first post!', 'created_at': datetime.now()},
        {'user_id': 1, 'title': 'Python Tips', 'content': 'Here are some Python tips...', 'created_at': datetime.now()},
        {'user_id': 2, 'title': 'Database Design', 'content': 'Let me share my thoughts on DB design...', 'created_at': datetime.now()},
        {'user_id': 3, 'title': 'Async Programming', 'content': 'Async/await is amazing!', 'created_at': datetime.now()},
    ]
    
    for post_data in posts_data:
        changeset = Post.changeset(post_data)
        if changeset.valid:
            post = await MainRepo.insert(changeset)
            print(f"✓ Created post: '{post.title}' by user {post.user_id}")
    
    print(f"\n✓ Created {len(users)} users and {len(posts_data)} posts")


async def display_current_state():
    """Display the current state of the database"""
    print("\n" + "="*70)
    print("CURRENT DATABASE STATE")
    print("="*70)
    
    # Show users
    all_users = await MainRepo.all(query.Query.from_schema(User))
    print(f"\nUsers ({len(all_users)}):")
    for user in all_users:
        print(f"  {user.id}. {user.name} - {user.email}")
    
    # Show posts
    all_posts = await MainRepo.all(query.Query.from_schema(Post))
    print(f"\nPosts ({len(all_posts)}):")
    for post in all_posts:
        print(f"  {post.id}. '{post.title}' by user {post.user_id}")
    
    # Show schema version
    async with aiosqlite.connect("migration_demo.db") as db:
        cursor = await db.execute("SELECT version, applied_at FROM schema_migrations ORDER BY applied_at")
        rows = await cursor.fetchall()
        print(f"\nSchema Version:")
        for version, applied_at in rows:
            print(f"  - {version} (applied: {applied_at})")


# =============================================================================
# Main
# =============================================================================

async def run_demo():
    print("\n" + "="*70)
    print("MIGRATION DEMO - PART A: INITIAL SETUP")
    print("="*70)
    
    try:
        sources: list[ConfigSource] = [
            otpylib_config.FileSource("config.json", format="json"),
            otpylib_config.EnvironmentSource(prefix="DBREPO_"),
        ]

        config_spec = otpylib_config.ConfigSpec(
            id="migration_demo_config",
            sources=sources,
            reload_interval=5.0
        )

        await supervisor.start_link(
            ConfigSupervisor,
            init_arg=config_spec,
            name=CONFIG_SUP
        )

        await setup_config()
        await create_initial_schema()
        
        print("\n" + "="*70)
        print("STARTING REPOSITORY")
        print("="*70)
        await MainRepo.start()
        print("✓ Repository started")
        
        await populate_initial_data()
        await display_current_state()
        
        print("\n" + "="*70)
        print("PART A COMPLETE!")
        print("="*70)
        print("✓ Database created with initial schema (V1)")
        print("✓ Sample data inserted")
        print("\nNext: Run demo_migration_b.py to apply migration to V2")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        print("\n" + "="*70)
        print("STOPPING REPOSITORY")
        print("="*70)
        try:
            await MainRepo.stop()
            print("✓ Repository stopped")
        except Exception as e:
            print(f"✓ Repository already stopped ({type(e).__name__})")


async def main():
    backend = AsyncIOBackend()
    await backend.initialize()
    set_runtime(backend)
    
    async def demo_process():
        try:
            await run_demo()
        except Exception as e:
            print(f"\n✗ Demo failed: {e}")
            import traceback
            traceback.print_exc()
    
    await process.spawn(demo_process, mailbox=True)
    await asyncio.sleep(5)
    await backend.shutdown()


if __name__ == "__main__":
    print("\n" + "="*70)
    print("OTPylib-dbrepo Migration Demo - Part A")
    print("Setting up initial schema and data")
    print("="*70)
    asyncio.run(main())
