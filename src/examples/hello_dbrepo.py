"""
hello_dbrepo.py

A comprehensive example demonstrating otpylib-dbrepo usage.

This example shows:
1. Setting up configuration
2. Defining schemas with relationships
3. Starting the repo
4. Basic CRUD operations
5. Query building
6. Changesets and validation
7. Transactions

Run with: python hello_dbrepo.py
"""

import asyncio
from datetime import datetime
from otpylib_dbrepo import repo, schema, fields, query, changeset
from otpylib import process, supervisor
from otpylib.runtime import set_runtime
from otpylib.runtime.backends.asyncio_backend.backend import AsyncIOBackend
from otpylib.module import OTPModule, SUPERVISOR
from otpylib.supervisor import PERMANENT, ONE_FOR_ONE
import otpylib_config
from otpylib_config.data import ConfigSpec, ConfigSource, CONFIG_SUP
from otpylib_config.lifecycle import ConfigSupervisor
from otpylib_dbrepo.changeset import Changeset


# =============================================================================
# 1. Define Schemas
# =============================================================================

class User(metaclass=schema.Schema, tablename="users"):
    """User schema with basic fields."""
    
    # Fields
    id = fields.Integer(primary_key=True, auto_increment=True)
    name = fields.String(max_length=100, required=True)
    email = fields.String(max_length=255, required=True, unique=True)
    age = fields.Integer(min_value=0, max_value=150)
    active = fields.Boolean(default=True)
    
    # Timestamps
    inserted_at = fields.DateTime(auto_now_add=True)
    updated_at = fields.DateTime(auto_now=True)
    
    # Relationship
    posts = fields.HasMany(references="Post", foreign_key="user_id")


class Post(metaclass=schema.Schema, tablename="posts"):
    """Post schema demonstrating foreign keys."""
    
    id = fields.Integer(primary_key=True, auto_increment=True)
    title = fields.String(max_length=200, required=True)
    content = fields.Text()
    published = fields.Boolean(default=False)
    
    # Foreign key to User
    user_id = fields.Integer(required=True)
    user = fields.BelongsTo(references="User", foreign_key="user_id")
    
    # Timestamps
    inserted_at = fields.DateTime(auto_now_add=True)
    updated_at = fields.DateTime(auto_now=True)


# =============================================================================
# 2. Create Repo Instance
# =============================================================================

# Create a repo instance
MainRepo = repo.Repo(
    otp_app="hello_app",
    config_path="hello_app.MainRepo",
    name="MainRepo"
)


# =============================================================================
# 3. Setup Functions
# =============================================================================

async def setup_config():
    """Configure the database connection."""
    print("\n" + "="*70)
    print("STEP 1: Configuring Database")
    print("="*70)
    
    # Set configuration for SQLite
    await otpylib_config.Config.put("db.repo.adapter", "sqlite")
    await otpylib_config.Config.put("db.repo.database", "hello_dbrepo.db")
    await otpylib_config.Config.put("db.repo.pool_name", "main_pool")
    await otpylib_config.Config.put("db.repo.pool_size", 5)
    await otpylib_config.Config.put("db.repo.max_overflow", 2)
    
    print("✓ Database configured: SQLite (hello_dbrepo.db)")
    print("✓ Connection pool: 5 connections + 2 overflow")


async def create_tables():
    """Create database tables manually (migrations not implemented yet)."""
    print("\n" + "="*70)
    print("STEP 2: Creating Database Tables")
    print("="*70)
    
    import aiosqlite
    
    async with aiosqlite.connect("hello_dbrepo.db") as db:
        # Create users table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                age INTEGER,
                active INTEGER DEFAULT 1,
                inserted_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # Create posts table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT,
                published INTEGER DEFAULT 0,
                user_id INTEGER NOT NULL,
                inserted_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
        """)
        
        await db.commit()
    
    print("✓ Created 'users' table")
    print("✓ Created 'posts' table")


# =============================================================================
# 4. CRUD Operations Examples
# =============================================================================

async def demo_insert():
    """Demonstrate INSERT operations with changesets."""
    print("\n" + "="*70)
    print("STEP 3: INSERT Operations")
    print("="*70)
    
    # Create a user with changeset
    user_data = {
        'name': 'Alice Johnson',
        'email': 'alice@example.com',
        'age': 30,
        'active': True,
        'inserted_at': datetime.now(),
        'updated_at': datetime.now(),
    }
    
    user_changeset: Changeset = User.changeset(user_data)
    
    if user_changeset.valid:
        result = await MainRepo.insert(user_changeset)
        print(f"✓ Inserted user: {result}")
        return result
    else:
        print(f"✗ Validation failed: {user_changeset.errors}")
        return None


async def demo_validation():
    """Demonstrate changeset validation."""
    print("\n" + "="*70)
    print("STEP 4: Changeset Validation")
    print("="*70)
    
    # Invalid user (missing required field)
    invalid_data = {
        'email': 'bob@example.com',
        'age': 25,
        'inserted_at': datetime.now(),
        'updated_at': datetime.now(),
    }
    
    invalid_changeset = User.changeset(invalid_data)
    print(f"✗ Invalid changeset: {invalid_changeset.errors}")
    
    # Valid user with custom validation
    valid_data = {
        'name': 'Bob Smith',
        'email': 'bob@example.com',
        'age': 25,
        'active': True,
        'inserted_at': datetime.now(),
        'updated_at': datetime.now(),
    }
    
    valid_changeset = (User.changeset(valid_data)
                      .validate_length('name', min=2, max=100)
                      .validate_format('email', r'^[\w\.-]+@[\w\.-]+\.\w+$')
                      .validate_number('age', min=18, max=120))
    
    if valid_changeset.valid:
        result = await MainRepo.insert(valid_changeset)
        print(f"✓ Inserted user with validation: {result}")
        return result
    else:
        print(f"✗ Validation failed: {valid_changeset.errors}")
        return None


async def demo_get():
    """Demonstrate GET operation."""
    print("\n" + "="*70)
    print("STEP 5: GET Operation")
    print("="*70)
    
    user = await MainRepo.get(User, 1)
    
    if user:
        print(f"✓ Found user: {user}")
        print(f"  - ID: {user.id}")
        print(f"  - Name: {user.name}")
        print(f"  - Email: {user.email}")
    else:
        print("✗ User not found")
    
    return user


async def demo_query():
    """Demonstrate query building."""
    print("\n" + "="*70)
    print("STEP 6: Query Building")
    print("="*70)
    
    # Simple query
    active_users_query = (query.Query.from_schema(User)
                         .where(active=True)
                         .order_by('name'))
    
    users = await MainRepo.all(active_users_query)
    print(f"✓ Found {len(users)} active users")
    for u in users:
        print(f"  - {u.name} ({u.email})")
    
    # Complex query with multiple conditions
    adult_query = (query.Query.from_schema(User)
                  .where(age__gte=18, active=True)
                  .order_by('-age')
                  .limit(10))
    
    adults = await MainRepo.all(adult_query)
    print(f"\n✓ Found {len(adults)} adult users (age >= 18)")
    
    return users


async def demo_update():
    """Demonstrate UPDATE operation."""
    print("\n" + "="*70)
    print("STEP 7: UPDATE Operation")
    print("="*70)
    
    # Get user to update
    user = await MainRepo.get(User, 1)
    
    if user is None:
        print("✗ User not found for update")
        return None
    
    # Create changeset with updates
    update_data = {
        'id': user.id,
        'name': user.name,
        'email': user.email,
        'age': 31,  # Updated age
        'active': user.active,
        'inserted_at': user.inserted_at,
        'updated_at': datetime.now(),
    }
    
    update_changeset = User.changeset(update_data)
    
    if update_changeset.valid:
        result = await MainRepo.update(update_changeset)
        print(f"✓ Updated user: {result}")
        print(f"  - New age: {result.age}")
        return result
    else:
        print(f"✗ Update validation failed: {update_changeset.errors}")
    
    return None


async def demo_delete():
    """Demonstrate DELETE operation."""
    print("\n" + "="*70)
    print("STEP 8: DELETE Operation")
    print("="*70)
    
    # Create a user to delete
    temp_user_data = {
        'name': 'Temporary User',
        'email': 'temp@example.com',
        'age': 25,
        'active': True,
        'inserted_at': datetime.now(),
        'updated_at': datetime.now(),
    }
    
    temp_changeset = User.changeset(temp_user_data)
    temp_user = await MainRepo.insert(temp_changeset)
    print(f"✓ Created temporary user: {temp_user}")
    
    # Delete the user
    result = await MainRepo.delete(temp_user)
    print(f"✓ Deleted user: {result}")
    
    # Verify deletion
    deleted_user = await MainRepo.get(User, temp_user.id)
    if deleted_user is None:
        print("✓ User successfully removed from database")
    else:
        print("✗ User still exists in database")


async def demo_transaction():
    """Demonstrate transaction handling."""
    print("\n" + "="*70)
    print("STEP 9: Transaction Handling")
    print("="*70)
    
    # Import atoms for result checking
    from otpylib_dbrepo.repo_worker import atoms
    
    async def create_user_and_post():
        """Create a user and their first post in a transaction."""
        # Create user
        user_data = {
            'name': 'Charlie Brown',
            'email': 'charlie@example.com',
            'age': 28,
            'active': True,
            'inserted_at': datetime.now(),
            'updated_at': datetime.now(),
        }
        user_changeset = User.changeset(user_data)
        user = await MainRepo.insert(user_changeset)
        
        # Create post for that user
        post_data = {
            'title': 'My First Post',
            'content': 'Hello, world! This is my first post.',
            'published': True,
            'user_id': user.id,
            'inserted_at': datetime.now(),
            'updated_at': datetime.now(),
        }
        post_changeset = Post.changeset(post_data)
        post = await MainRepo.insert(post_changeset)
        
        return {'user': user, 'post': post}
    
    # Test 1: Successful transaction
    try:
        result = await MainRepo.transaction(create_user_and_post)
        
        # Check for atoms.OK in result
        if atoms.OK in result:
            data = result[atoms.OK]
            print(f"✓ Transaction completed successfully")
            print(f"  - User: {data['user'].name}")
            print(f"  - Post: {data['post'].title}")
        else:
            error = result.get(atoms.ERROR, 'Unknown error')
            print(f"✗ Transaction failed: {error}")
    except Exception as e:
        print(f"✗ Transaction failed with exception: {e}")
        import traceback
        traceback.print_exc()
    
    # Test 2: Transaction that should rollback
    async def failing_transaction():
        """Transaction that will fail and rollback."""
        # Create user
        user_data = {
            'name': 'Dave Wilson',
            'email': 'dave@example.com',
            'age': 35,
            'active': True,
            'inserted_at': datetime.now(),
            'updated_at': datetime.now(),
        }
        user_changeset = User.changeset(user_data)
        user = await MainRepo.insert(user_changeset)
        
        # Try to create user with duplicate email (will fail)
        duplicate_data = {
            'name': 'Dave Clone',
            'email': 'dave@example.com',  # Duplicate!
            'age': 36,
            'active': True,
            'inserted_at': datetime.now(),
            'updated_at': datetime.now(),
        }
        duplicate_changeset = User.changeset(duplicate_data)
        duplicate_user = await MainRepo.insert(duplicate_changeset)
        
        return {'user': user, 'duplicate': duplicate_user}
    
    try:
        result = await MainRepo.transaction(failing_transaction)
        
        if atoms.OK in result:
            print(f"✗ Transaction should have failed but didn't")
        else:
            error = result.get(atoms.ERROR, 'Unknown error')
            print(f"✓ Transaction correctly rolled back: {error}")
            
            # Verify Dave was not inserted
            dave_query = query.Query.from_schema(User).where(email='dave@example.com')
            daves = await MainRepo.all(dave_query)
            if len(daves) == 0:
                print(f"✓ Rollback successful - Dave was not inserted")
            else:
                print(f"✗ Rollback failed - Dave was inserted")
    except Exception as e:
        print(f"✗ Transaction test failed with exception: {e}")
        import traceback
        traceback.print_exc()


# =============================================================================
# 5. Main Function
# =============================================================================

async def run_demo():
    """Run all examples."""
    print("\n" + "="*70)
    print("OTPYLIB-DBREPO DEMONSTRATION")
    print("="*70)
    
    try:
        # Configure config manager
        sources: list[ConfigSource] = [
            otpylib_config.FileSource("config.json", format="json"),
            otpylib_config.EnvironmentSource(prefix="DBREPO_"),
        ]

        config_spec = otpylib_config.ConfigSpec(
            id="hello_config",
            sources=sources,
            reload_interval=5.0
        )

        config_pid = await supervisor.start_link(
            ConfigSupervisor,
            init_arg=config_spec,
            name=CONFIG_SUP
        )

        # Setup
        await setup_config()
        await create_tables()
        
        # Start the repo
        print("\n" + "="*70)
        print("STARTING REPOSITORY")
        print("="*70)
        await MainRepo.start()
        print("✓ Repository started successfully")
        
        # Run demonstrations
        await demo_insert()
        await demo_validation()
        await demo_get()
        await demo_query()
        await demo_update()
        await demo_delete()
        await demo_transaction()
        
        # Success!
        print("\n" + "="*70)
        print("DEMONSTRATION COMPLETE!")
        print("="*70)
        print("✓ All operations completed successfully")
        print("✓ Database file: hello_dbrepo.db")
        
    except Exception as e:
        print(f"\n✗ Error during demonstration: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Stop the repo
        print("\n" + "="*70)
        print("STOPPING REPOSITORY")
        print("="*70)
        try:
            await MainRepo.stop()
            print("✓ Repository stopped successfully")
        except Exception as e:
            print(f"✓ Repository already stopped ({type(e).__name__})")


async def main():
    """Main entry point - initialize backend and run demo."""
    
    # Initialize the OTPylib backend
    backend = AsyncIOBackend()
    await backend.initialize()
    set_runtime(backend)
    
    # Spawn the demo process
    async def demo_process():
        try:
            await run_demo()
        except Exception as e:
            print(f"\n✗ Demo failed: {e}")
            import traceback
            traceback.print_exc()
    
    await process.spawn(demo_process, mailbox=True)
    
    # Keep running for demo duration
    await asyncio.sleep(10)
    await backend.shutdown()


if __name__ == "__main__":
    print("\n" + "="*70)
    print("OTPylib-dbrepo Hello World Example")
    print("Featuring: Database Operations with Ecto-like API!")
    print("="*70)
    asyncio.run(main())
