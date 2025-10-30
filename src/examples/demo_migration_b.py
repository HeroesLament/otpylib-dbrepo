"""
demo_migration_b.py - Schema Evolution with Migration

Migrates from V1 to V2 schema, adding new fields while preserving existing data.

Schema V1 → V2 Changes:
- users: 
  + Add 'active' (boolean, default True)
  + Add 'updated_at' (timestamp)
  + Add 'age' (integer, nullable)
- posts:
  + Add 'published' (boolean, default False)
  + Add 'updated_at' (timestamp)
  + Add 'view_count' (integer, default 0)

Migration preserves all existing data and backfills new fields with defaults.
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
# Schema V2 - Evolved Version
# =============================================================================

class User(metaclass=schema.Schema, tablename="users"):
    """User schema - Version 2 (with new fields)"""
    id = fields.Integer(primary_key=True, auto_increment=True)
    name = fields.String(max_length=100, required=True)
    email = fields.String(max_length=255, required=True, unique=True)
    age = fields.Integer(min_value=0, max_value=150)  # NEW: nullable age field
    active = fields.Boolean(default=True)  # NEW: active status
    created_at = fields.DateTime(auto_now_add=True)
    updated_at = fields.DateTime(auto_now=True)  # NEW: track updates


class Post(metaclass=schema.Schema, tablename="posts"):
    """Post schema - Version 2 (with new fields)"""
    id = fields.Integer(primary_key=True, auto_increment=True)
    user_id = fields.Integer(required=True)
    title = fields.String(max_length=200, required=True)
    content = fields.Text()
    published = fields.Boolean(default=False)  # NEW: publication status
    view_count = fields.Integer(default=0)  # NEW: track views
    created_at = fields.DateTime(auto_now_add=True)
    updated_at = fields.DateTime(auto_now=True)  # NEW: track updates


# =============================================================================
# Repository
# =============================================================================

MainRepo = repo.Repo(
    otp_app="migration_demo",
    config_path="migration_demo.MainRepo",
    name="MainRepo"
)


# =============================================================================
# Migration Logic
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


async def show_schema_before_migration():
    """Display current schema structure before migration"""
    print("\n" + "="*70)
    print("CURRENT SCHEMA (V1)")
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


async def migrate_to_v2():
    """Execute migration from V1 to V2"""
    print("\n" + "="*70)
    print("MIGRATING SCHEMA V1 → V2")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Migrate users table
        print("\n📝 Migrating 'users' table...")
        
        # Add 'active' column (default True)
        await db.execute("ALTER TABLE users ADD COLUMN active INTEGER DEFAULT 1")
        print("  ✓ Added 'active' column (default: 1/True)")
        
        # Add 'updated_at' column (use created_at as initial value)
        await db.execute("ALTER TABLE users ADD COLUMN updated_at TEXT")
        await db.execute("UPDATE users SET updated_at = created_at")
        print("  ✓ Added 'updated_at' column (backfilled from created_at)")
        
        # Add 'age' column (nullable)
        await db.execute("ALTER TABLE users ADD COLUMN age INTEGER")
        print("  ✓ Added 'age' column (nullable)")
        
        # Migrate posts table
        print("\n📝 Migrating 'posts' table...")
        
        # Add 'published' column (default False)
        await db.execute("ALTER TABLE posts ADD COLUMN published INTEGER DEFAULT 0")
        print("  ✓ Added 'published' column (default: 0/False)")
        
        # Add 'view_count' column (default 0)
        await db.execute("ALTER TABLE posts ADD COLUMN view_count INTEGER DEFAULT 0")
        print("  ✓ Added 'view_count' column (default: 0)")
        
        # Add 'updated_at' column (use created_at as initial value)
        await db.execute("ALTER TABLE posts ADD COLUMN updated_at TEXT")
        await db.execute("UPDATE posts SET updated_at = created_at")
        print("  ✓ Added 'updated_at' column (backfilled from created_at)")
        
        # Record migration
        await db.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            ("v2_add_fields", datetime.now().isoformat())
        )
        
        await db.commit()
    
    print("\n✓ Migration to V2 completed successfully")


async def show_schema_after_migration():
    """Display schema structure after migration"""
    print("\n" + "="*70)
    print("NEW SCHEMA (V2)")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        # Get users table info
        cursor = await db.execute("PRAGMA table_info(users)")
        user_cols = await cursor.fetchall()
        print("\nusers table columns:")
        for col in user_cols:
            new_marker = " [NEW]" if col[1] in ['active', 'updated_at', 'age'] else ""
            print(f"  - {col[1]} ({col[2]}){new_marker}")
        
        # Get posts table info
        cursor = await db.execute("PRAGMA table_info(posts)")
        post_cols = await cursor.fetchall()
        print("\nposts table columns:")
        for col in post_cols:
            new_marker = " [NEW]" if col[1] in ['published', 'view_count', 'updated_at'] else ""
            print(f"  - {col[1]} ({col[2]}){new_marker}")


async def verify_data_preserved():
    """Verify that existing data was preserved during migration"""
    print("\n" + "="*70)
    print("VERIFYING DATA PRESERVATION")
    print("="*70)
    
    # Check users
    all_users = await MainRepo.all(query.Query.from_schema(User))
    print(f"\n✓ Users preserved: {len(all_users)}")
    for user in all_users:
        print(f"  {user.id}. {user.name} - active={user.active}, age={user.age}")
    
    # Check posts
    all_posts = await MainRepo.all(query.Query.from_schema(Post))
    print(f"\n✓ Posts preserved: {len(all_posts)}")
    for post in all_posts:
        print(f"  {post.id}. '{post.title}' - published={post.published}, views={post.view_count}")


async def demonstrate_new_features():
    """Demonstrate using the new fields"""
    print("\n" + "="*70)
    print("DEMONSTRATING NEW FEATURES")
    print("="*70)
    
    # Update a user with new fields
    print("\n📝 Updating user with new 'age' field...")
    user: User = await MainRepo.get(User, 1)
    if user:
        update_data = {
            'id': user.id,
            'name': user.name,
            'email': user.email,
            'age': 28,  # NEW FIELD
            'active': user.active,
            'created_at': user.created_at,
            'updated_at': datetime.now(),
        }
        changeset = User.changeset(update_data)
        updated_user = await MainRepo.update(changeset)
        print(f"  ✓ Updated {updated_user.name} - age is now {updated_user.age}")
    
    # Publish a post with new fields
    print("\n📝 Publishing a post with new 'published' field...")
    post = await MainRepo.get(Post, 1)
    if post:
        update_data = {
            'id': post.id,
            'user_id': post.user_id,
            'title': post.title,
            'content': post.content,
            'published': True,  # NEW FIELD
            'view_count': 42,  # NEW FIELD
            'created_at': post.created_at,
            'updated_at': datetime.now(),
        }
        changeset = Post.changeset(update_data)
        updated_post = await MainRepo.update(changeset)
        print(f"  ✓ Published '{updated_post.title}' - {updated_post.view_count} views")
    
    # Query using new fields
    print("\n📝 Querying with new fields...")
    active_users = await MainRepo.all(
        query.Query.from_schema(User).where(active=True)
    )
    print(f"  ✓ Found {len(active_users)} active users")
    
    published_posts = await MainRepo.all(
        query.Query.from_schema(Post).where(published=True)
    )
    print(f"  ✓ Found {len(published_posts)} published posts")


async def show_migration_history():
    """Display the migration history"""
    print("\n" + "="*70)
    print("MIGRATION HISTORY")
    print("="*70)
    
    async with aiosqlite.connect("migration_demo.db") as db:
        cursor = await db.execute(
            "SELECT version, applied_at FROM schema_migrations ORDER BY applied_at"
        )
        rows = await cursor.fetchall()
        print("\nSchema versions:")
        for i, (version, applied_at) in enumerate(rows, 1):
            print(f"  {i}. {version}")
            print(f"     Applied: {applied_at}")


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
    print("MIGRATION DEMO - PART B: SCHEMA EVOLUTION")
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
        
        if current_version != "v1_initial":
            print(f"\n⚠️  Expected version 'v1_initial', found '{current_version}'")
            print("Please run demo_migration_a.py first!")
            return
        
        # Show current state
        await show_schema_before_migration()
        
        # Execute migration
        await migrate_to_v2()
        
        # Show new state
        await show_schema_after_migration()
        
        # Start repo with new schema
        print("\n" + "="*70)
        print("STARTING REPOSITORY")
        print("="*70)
        await MainRepo.start()
        print("✓ Repository started with V2 schema")
        
        # Verify data and demonstrate features
        await verify_data_preserved()
        await demonstrate_new_features()
        await show_migration_history()
        
        print("\n" + "="*70)
        print("PART B COMPLETE!")
        print("="*70)
        print("✓ Schema migrated from V1 to V2")
        print("✓ All existing data preserved")
        print("✓ New fields added and functional")
        print("\nNext: Run demo_migration_c.py to rollback to V1")
        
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
    print("OTPylib-dbrepo Migration Demo - Part B")
    print("Evolving schema from V1 to V2")
    print("="*70)
    asyncio.run(main())
