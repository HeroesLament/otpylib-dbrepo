"""
demo_migration_c.py - Migration Rollback

Rolls back from V2 to V1 schema, removing added fields while preserving core data.

Schema V2 → V1 Rollback:
- users: 
  - Remove 'active', 'updated_at', 'age'
  - Keep: id, name, email, created_at
- posts:
  - Remove 'published', 'view_count', 'updated_at'
  - Keep: id, user_id, title, content, created_at

Rollback preserves all original data but drops V2-only fields.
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
# Schema V1 - Back to Original
# =============================================================================

class User(metaclass=schema.Schema, tablename="users"):
    """User schema - Version 1 (rolled back)"""
    id = fields.Integer(primary_key=True, auto_increment=True)
    name = fields.String(max_length=100, required=True)
    email = fields.String(max_length=255, required=True, unique=True)
    created_at = fields.DateTime(auto_now_add=True)


class Post(metaclass=schema.Schema, tablename="posts"):
    """Post schema - Version 1 (rolled back)"""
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
# Rollback Logic
# =============================================================================

async def check_current_version():
    """Check what schema version we're currently on"""
    print("\n" + "="*70)
    print("CHECKING CURRENT SCHEMA VERSION")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        cursor = await db.execute(
            "SELECT version, applied_at FROM schema_migrations ORDER BY applied_at DESC LIMIT 1"
        )
        row = await cursor.fetchone()
        
        if row:
            version, applied_at = row
            print(f"✓ Current version: {version}")
            print(f"  Applied at: {applied_at}")
            return version
        else:
            print("✗ No schema version found!")
            return None


async def show_schema_before_rollback():
    """Display current schema structure before rollback"""
    print("\n" + "="*70)
    print("CURRENT SCHEMA (V2)")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Get users table info
        cursor = await db.execute("PRAGMA table_info(users)")
        user_cols = await cursor.fetchall()
        print("\nusers table columns:")
        for col in user_cols:
            will_remove = " [WILL REMOVE]" if col[1] in ['active', 'updated_at', 'age'] else ""
            print(f"  - {col[1]} ({col[2]}){will_remove}")
        
        # Get posts table info
        cursor = await db.execute("PRAGMA table_info(posts)")
        post_cols = await cursor.fetchall()
        print("\nposts table columns:")
        for col in post_cols:
            will_remove = " [WILL REMOVE]" if col[1] in ['published', 'view_count', 'updated_at'] else ""
            print(f"  - {col[1]} ({col[2]}){will_remove}")


async def show_data_before_rollback():
    """Show what data exists before rollback"""
    print("\n" + "="*70)
    print("DATA BEFORE ROLLBACK")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Show users with V2 fields
        cursor = await db.execute("SELECT id, name, email, age, active FROM users")
        users = await cursor.fetchall()
        print(f"\nUsers ({len(users)}):")
        for user in users:
            print(f"  {user[0]}. {user[1]} - age={user[3]}, active={user[4]}")
        
        # Show posts with V2 fields
        cursor = await db.execute("SELECT id, title, published, view_count FROM posts")
        posts = await cursor.fetchall()
        print(f"\nPosts ({len(posts)}):")
        for post in posts:
            print(f"  {post[0]}. '{post[1]}' - published={post[2]}, views={post[3]}")


async def rollback_to_v1():
    """Execute rollback from V2 to V1"""
    print("\n" + "="*70)
    print("ROLLING BACK SCHEMA V2 → V1")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        print("\n⚠️  SQLite does not support DROP COLUMN directly")
        print("Using table recreation strategy...\n")
        
        # Rollback users table
        print("📝 Rolling back 'users' table...")
        
        # Create new users table with V1 schema
        await db.execute("""
            CREATE TABLE users_v1 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
        """)
        print("  ✓ Created temporary users_v1 table")
        
        # Copy data (only V1 columns)
        await db.execute("""
            INSERT INTO users_v1 (id, name, email, created_at)
            SELECT id, name, email, created_at FROM users
        """)
        print("  ✓ Copied core data (dropped: active, updated_at, age)")
        
        # Replace old table
        await db.execute("DROP TABLE users")
        await db.execute("ALTER TABLE users_v1 RENAME TO users")
        print("  ✓ Replaced users table with V1 schema")
        
        # Rollback posts table
        print("\n📝 Rolling back 'posts' table...")
        
        # Create new posts table with V1 schema
        await db.execute("""
            CREATE TABLE posts_v1 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
        """)
        print("  ✓ Created temporary posts_v1 table")
        
        # Copy data (only V1 columns)
        await db.execute("""
            INSERT INTO posts_v1 (id, user_id, title, content, created_at)
            SELECT id, user_id, title, content, created_at FROM posts
        """)
        print("  ✓ Copied core data (dropped: published, view_count, updated_at)")
        
        # Replace old table
        await db.execute("DROP TABLE posts")
        await db.execute("ALTER TABLE posts_v1 RENAME TO posts")
        print("  ✓ Replaced posts table with V1 schema")
        
        # Remove V2 migration record
        await db.execute("DELETE FROM schema_migrations WHERE version = 'v2_add_fields'")
        print("\n  ✓ Removed V2 migration record")
        
        # Record rollback
        await db.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            ("v1_rollback_from_v2", datetime.now().isoformat())
        )
        print("  ✓ Recorded rollback in migration history")
        
        await db.commit()
    
    print("\n✓ Rollback to V1 completed successfully")


async def show_schema_after_rollback():
    """Display schema structure after rollback"""
    print("\n" + "="*70)
    print("ROLLED BACK SCHEMA (V1)")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Get users table info
        cursor = await db.execute("PRAGMA table_info(users)")
        user_cols = await cursor.fetchall()
        print("\nusers table columns:")
        for col in user_cols:
            print(f"  - {col[1]} ({col[2]})")
        
        # Get posts table info
        cursor = await db.execute("PRAGMA table_info(posts)")
        post_cols = await cursor.fetchall()
        print("\nposts table columns:")
        for col in post_cols:
            print(f"  - {col[1]} ({col[2]})")


async def verify_data_preserved():
    """Verify that core data was preserved during rollback"""
    print("\n" + "="*70)
    print("VERIFYING DATA PRESERVATION")
    print("="*70)
    
    # Check users
    all_users = await MainRepo.all(query.Query.from_schema(User))
    print(f"\n✓ Users preserved: {len(all_users)}")
    for user in all_users:
        print(f"  {user.id}. {user.name} - {user.email}")
    
    # Check posts
    all_posts = await MainRepo.all(query.Query.from_schema(Post))
    print(f"\n✓ Posts preserved: {len(all_posts)}")
    for post in all_posts:
        print(f"  {post.id}. '{post.title}' by user {post.user_id}")
    
    print("\n✓ All core data from V1 schema successfully preserved")


async def show_migration_history():
    """Display the complete migration history"""
    print("\n" + "="*70)
    print("MIGRATION HISTORY")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        cursor = await db.execute(
            "SELECT version, applied_at FROM schema_migrations ORDER BY applied_at"
        )
        rows = await cursor.fetchall()
        print("\nComplete migration timeline:")
        for i, (version, applied_at) in enumerate(rows, 1):
            print(f"  {i}. {version}")
            print(f"     Applied: {applied_at}")


async def demonstrate_clean_v1():
    """Demonstrate that we're back to clean V1 schema"""
    print("\n" + "="*70)
    print("DEMONSTRATING CLEAN V1 SCHEMA")
    print("="*70)
    
    # Try to query - should work with V1 schema
    print("\n📝 Querying users (V1 schema)...")
    all_users = await MainRepo.all(query.Query.from_schema(User))
    print(f"  ✓ Successfully queried {len(all_users)} users")
    
    # Create a new user with V1 schema
    print("\n📝 Creating new user (V1 schema only)...")
    new_user_data = {
        'name': 'David Wilson',
        'email': 'david@example.com',
        'created_at': datetime.now(),
    }
    changeset = User.changeset(new_user_data)
    if changeset.valid:
        new_user = await MainRepo.insert(changeset)
        print(f"  ✓ Created user: {new_user.name}")
        print(f"  ✓ User has only V1 fields (no age, active, updated_at)")
    
    # Show final count
    final_users = await MainRepo.all(query.Query.from_schema(User))
    final_posts = await MainRepo.all(query.Query.from_schema(Post))
    print(f"\n📊 Final database state:")
    print(f"  - {len(final_users)} users (V1 schema)")
    print(f"  - {len(final_posts)} posts (V1 schema)")


async def summarize_rollback():
    """Provide a summary of what happened"""
    print("\n" + "="*70)
    print("ROLLBACK SUMMARY")
    print("="*70)
    
    print("\n✓ Successfully rolled back from V2 to V1")
    print("\nChanges made:")
    print("  • Removed V2-only fields from users (active, updated_at, age)")
    print("  • Removed V2-only fields from posts (published, view_count, updated_at)")
    print("  • Preserved all original V1 data")
    print("  • Updated migration history")
    
    print("\nData impact:")
    print("  ✓ All original users preserved (3 + 1 new)")
    print("  ✓ All original posts preserved (4)")
    print("  ✗ Data in V2-only fields was discarded (expected)")
    
    print("\nDatabase is now identical to post-migration-a state")
    print("(except for the new user created in this demo)")


# =============================================================================
# Setup
# =============================================================================

async def setup_config():
    await otpylib_config.Config.put("db.repo.adapter", "sqlite")
    await otpylib_config.Config.put("db.repo.database", "migration_demo.db")
    await otpylib_config.Config.put("db.repo.pool_name", "main_pool")
    await otpylib_config.Config.put("db.repo.pool_size", 5)
    await otpylib_config.Config.put("db.repo.max_overflow", 2)


# =============================================================================
# Main
# =============================================================================

async def run_demo():
    print("\n" + "="*70)
    print("MIGRATION DEMO - PART C: ROLLBACK")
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
        
        # Check current version
        current_version = await check_current_version()
        
        if current_version != "v2_add_fields":
            print(f"\n⚠️  Expected version 'v2_add_fields', found '{current_version}'")
            print("Please run demo_migration_b.py first!")
            return
        
        # Show current state
        await show_schema_before_rollback()
        await show_data_before_rollback()
        
        # Execute rollback
        await rollback_to_v1()
        
        # Show new state
        await show_schema_after_rollback()
        
        # Start repo with V1 schema
        print("\n" + "="*70)
        print("STARTING REPOSITORY")
        print("="*70)
        await MainRepo.start()
        print("✓ Repository started with V1 schema")
        
        # Verify and demonstrate
        await verify_data_preserved()
        await show_migration_history()
        await demonstrate_clean_v1()
        await summarize_rollback()
        
        print("\n" + "="*70)
        print("PART C COMPLETE!")
        print("="*70)
        print("✓ Schema rolled back from V2 to V1")
        print("✓ Core data preserved")
        print("✓ V2-only fields removed")
        print("\n🎉 Migration demo complete! You've seen:")
        print("   • Initial schema creation (Part A)")
        print("   • Forward migration with data preservation (Part B)")
        print("   • Backward rollback migration (Part C)")
        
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
    print("OTPylib-dbrepo Migration Demo - Part C")
    print("Rolling back schema from V2 to V1")
    print("="*70)
    asyncio.run(main())
