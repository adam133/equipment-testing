#!/usr/bin/env python3
"""Write a test record to equip.ag_equipment.test table.

This script writes a single record to the actual test table to verify
that the database connection and write operations work correctly.

Set DUCKDB_DEBUG environment variable for extra debugging:
  export DUCKDB_DEBUG=1
  uv run python scripts/write_test_record.py
"""

import logging
import os
import sys
from pathlib import Path

# Enable DuckDB debug logging if requested
if os.getenv("DUCKDB_DEBUG"):
    logging.getLogger("duckdb").setLevel(logging.DEBUG)

# Add src directory to path so we can import core modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from core.databricks_utils import get_table_manager

# Configure logging - set to DEBUG if DUCKDB_DEBUG is set
log_level = logging.DEBUG if os.getenv("DUCKDB_DEBUG") else logging.INFO
logging.basicConfig(
    level=log_level,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)


def check_credentials():
    """Check and display Databricks credentials."""
    logger.info("\n" + "=" * 70)
    logger.info("Checking Databricks Credentials")
    logger.info("=" * 70)

    token = os.getenv("DATABRICKS_TOKEN", "").strip()
    host = os.getenv("DATABRICKS_HOST", "").strip()

    if not token:
        logger.error("✗ DATABRICKS_TOKEN is not set")
        return False
    else:
        # Show masked token for security
        masked_token = token[:10] + "..." if len(token) > 10 else "***"
        logger.info(f"✓ DATABRICKS_TOKEN is set: {masked_token}")

    if not host:
        logger.error("✗ DATABRICKS_HOST is not set")
        return False
    else:
        logger.info(f"✓ DATABRICKS_HOST is set: {host}")

    logger.info("✓ Credentials found!")
    return True


def check_network():
    """Test network connectivity to the Databricks endpoint."""
    import socket

    logger.info("\n" + "=" * 70)
    logger.info("Checking Network Connectivity")
    logger.info("=" * 70)

    host = os.getenv("DATABRICKS_HOST", "").strip()
    if not host:
        logger.error("✗ DATABRICKS_HOST not set, skipping network check")
        return False

    # Parse the hostname from the host string
    # Handle cases like "https://host.com" or just "host.com"
    if host.startswith("http://"):
        host = host[7:]
    elif host.startswith("https://"):
        host = host[8:]

    # Remove any path
    hostname = host.split("/")[0]

    logger.info(f"Testing DNS resolution for: {hostname}")

    try:
        # Try to resolve the hostname
        ip = socket.gethostbyname(hostname)
        logger.info(f"✓ DNS resolved: {hostname} → {ip}")

        # Try to connect to the host on port 443 (HTTPS)
        logger.info(f"Testing HTTPS connectivity to {hostname}:443...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)

        result = sock.connect_ex((hostname, 443))
        sock.close()

        if result == 0:
            logger.info(f"✓ Port 443 (HTTPS) is reachable")
            return True
        else:
            logger.warning(f"✗ Port 443 (HTTPS) is not reachable (error code: {result})")
            logger.warning(f"  The endpoint might be blocked by a firewall or VPN issue")
            return False

    except socket.gaierror as e:
        logger.error(f"✗ DNS resolution failed for {hostname}")
        logger.error(f"  Error: {e}")
        logger.error(f"  Check that DATABRICKS_HOST is correct")
        return False
    except Exception as e:
        logger.error(f"✗ Network check failed: {e}")
        return False


def test_databricks_http():
    """Test direct HTTP connection to Databricks API."""
    import httpx
    
    logger.info("\n" + "=" * 70)
    logger.info("Testing Databricks HTTP API")
    logger.info("=" * 70)
    
    host = os.getenv("DATABRICKS_HOST", "").strip()
    token = os.getenv("DATABRICKS_TOKEN", "").strip()
    
    if not host or not token:
        logger.warning("⚠ Skipping HTTP test (missing credentials)")
        return
    
    # Ensure host has protocol
    if not host.startswith("http"):
        host = f"https://{host}"
    
    # Ensure token has Bearer prefix
    if not token.startswith("Bearer"):
        token = f"Bearer {token}"
    
    try:
        logger.info(f"Testing HTTP GET to {host}/api/2.1/unity-catalog/catalogs")
        
        headers = {
            "Authorization": token,
            "User-Agent": "DuckDB-Python",
        }
        
        # Use httpx with a short timeout to test
        with httpx.Client(timeout=10) as client:
            response = client.get(
                f"{host}/api/2.1/unity-catalog/catalogs",
                headers=headers,
            )
            
            logger.info(f"✓ HTTP Response: {response.status_code}")
            if response.status_code == 200:
                logger.info("✓ Authentication successful!")
                return True
            elif response.status_code == 401:
                logger.error("✗ Authentication failed (401 Unauthorized)")
                logger.error("  Check that DATABRICKS_TOKEN is valid")
                return False
            elif response.status_code == 403:
                logger.error("✗ Access denied (403 Forbidden)")
                logger.error("  Check token permissions")
                return False
            else:
                logger.warning(f"⚠ Unexpected status code: {response.status_code}")
                logger.warning(f"  Response: {response.text[:200]}")
                return False
                
    except Exception as e:
        logger.error(f"✗ HTTP test failed: {e}")
        return False


def main():
    """Write a test record to equip.ag_equipment.test table."""
    logger.info("=" * 70)
    logger.info("Writing Test Record to equip.ag_equipment.test")
    logger.info("=" * 70)

    # Check credentials first
    if not check_credentials():
        return 1

    # Check network connectivity
    check_network()
    
    # Test direct HTTP to Databricks API
    test_databricks_http()

    try:
        # Step 1: Get the table manager
        logger.info("\nStep 1: Initializing table manager...")
        
        # Log the configuration being used
        token = os.getenv("DATABRICKS_TOKEN", "")
        host = os.getenv("DATABRICKS_HOST", "")
        logger.debug(f"  Token (masked): {token[:10]}..." if token else "  Token: NOT SET")
        logger.debug(f"  Host: {host}")
        
        manager = get_table_manager()
        logger.info("✓ Table manager initialized successfully")
        
        # Step 1.5: Try a simple query to test catalog connectivity
        logger.info("\nStep 1.5: Testing catalog connectivity and listing tables...")
        try:
            # Try to count rows in the test table to verify access
            import duckdb
            conn = manager._get_connection()
            
            # First, list all available tables in the current catalog
            logger.info("Searching for 'test' table in all schemas...")
            try:
                tables = conn.execute(
                    "SELECT table_schema, table_name FROM information_schema.tables WHERE table_name = 'test' ORDER BY table_schema"
                ).fetchall()
                if tables:
                    for schema, table in tables:
                        logger.info(f"  Found: {schema}.{table}")
                else:
                    logger.warning("  ✗ 'test' table not found in any schema")
                    
                    # List all available tables
                    logger.info("Available tables:")
                    all_tables = conn.execute(
                        "SELECT table_schema, table_name FROM information_schema.tables ORDER BY table_schema, table_name"
                    ).fetchall()
                    for schema, table in all_tables:
                        logger.info(f"  - {schema}.{table}")
            except Exception as e:
                logger.warning(f"  Could not list tables: {e}")
            
            # Now try the COUNT query on the expected location
            logger.info("Attempting to connect to equip.ag_equipment.test...")
            count_result = conn.execute(
                "SELECT COUNT(*) FROM equip.ag_equipment.test"
            ).fetchall()
            count = count_result[0][0] if count_result else 0
            logger.info(f"✓ Catalog test successful, table has {count} records")
        except Exception as e:
            logger.warning(f"⚠ Catalog test query failed: {e}")
            logger.warning("  Proceeding with insert anyway...")

        # Step 2: Prepare the test record
        logger.info("\nStep 2: Preparing test record...")
        test_record = {"col1": 42}  # Column "col1" with integer value 42
        logger.info(f"  Record to insert: {test_record}")
        logger.info(f"  Table: equip.ag_equipment.test")
        logger.info(f"  Column: 'col1' (INTEGER)")
        logger.info(f"  Value: 42")

        # Step 3: Insert the record - Use Databricks API directly since DuckDB's UC extension has issues
        logger.info("\nStep 3: Inserting record via Databricks REST API...")
        
        try:
            import httpx
            import json
            
            host = os.getenv("DATABRICKS_HOST", "").strip()
            token = os.getenv("DATABRICKS_TOKEN", "").strip()
            
            if not host.startswith("http"):
                host_url = f"https://{host}"
            else:
                host_url = host
            
            # Prepare the INSERT request via Databricks SQL API
            sql_query = "INSERT INTO equip.ag_equipment.test (col1) VALUES (42)"
            
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
            
            payload = {
                "sql": sql_query,
            }
            
            logger.info(f"  Endpoint: {host_url}/api/2.0/sql/statements")
            logger.info(f"  SQL: {sql_query}")
            
            with httpx.Client(timeout=30) as client:
                response = client.post(
                    f"{host_url}/api/2.0/sql/statements",
                    headers=headers,
                    json=payload,
                )
                
                logger.info(f"✓ HTTP Response: {response.status_code}")
                
                if response.status_code == 200:
                    result = response.json()
                    logger.info(f"✓ Record inserted successfully via Databricks API!")
                    logger.info(f"  Result: {json.dumps(result, indent=2)[:200]}...")
                else:
                    error_detail = response.text[:500]
                    logger.error(f"✗ API call failed: {response.status_code}")
                    logger.error(f"  Response: {error_detail}")
                    raise Exception(f"Databricks API returned {response.status_code}: {error_detail}")
                    
        except Exception as e:
            logger.error(f"✗ API insert failed: {e}")
            logger.error("Falling back to attempting DuckDB insert...")
            
            # Fall back to DuckDB approach
            try:
                manager.insert_records("test", [test_record])
            except Exception as e2:
                logger.error(f"DuckDB insert also failed: {e2}")
                raise
        
        logger.info("✓ Record inserted successfully!")

        # Step 4: Query to verify
        logger.info("\nStep 4: Querying table to verify insert...")
        results = manager.query_table("test")
        logger.info(f"✓ Query successful!")
        logger.info(f"  Total records in table: {len(results)}")

        if results:
            logger.info(f"  Latest records:")
            # Show last 5 records
            for i, record in enumerate(results[-5:], 1):
                logger.info(f"    {i}. {record}")

        logger.info("\n" + "=" * 70)
        logger.info("✓ SUCCESS: Test record written and verified!")
        logger.info("=" * 70)
        return 0

    except Exception as e:
        logger.error("\n" + "=" * 70)
        logger.error(f"✗ FAILED: {type(e).__name__}")
        logger.error("=" * 70)
        logger.error(f"\nError details: {e}")

        # Show what credentials were being used
        host = os.getenv("DATABRICKS_HOST", "").strip()
        logger.error(f"\nCredentials being used:")
        logger.error(f"  DATABRICKS_HOST: {host}")

        # Provide specific guidance for connection errors
        if "Could not establish connection" in str(e):
            logger.error("\n⚠ Connection Error (Cannot reach Databricks endpoint):")
            logger.error("  Possible causes:")
            logger.error("    1. DATABRICKS_HOST is incorrect or unreachable")
            logger.error("    2. Network/firewall blocking the endpoint")
            logger.error("    3. Databricks instance is down or unavailable")
            logger.error("    4. Incorrect endpoint format")
            logger.error("\n  Debugging steps:")
            logger.error("    • Verify DATABRICKS_HOST is correct:")
            logger.error("      export DATABRICKS_HOST='your-workspace.databricks.com'")
            logger.error("    • Check if endpoint is reachable:")
            logger.error("      curl -I https://<your-host>/api/2.1/unity-catalog/")
            logger.error("    • Check firewall/VPN connection")
            logger.error("    • Verify Databricks instance is running")
        elif "DATABRICKS" in str(e):
            logger.error("\n⚠ Credentials Error:")
            logger.error("  Make sure both are set:")
            logger.error("    export DATABRICKS_TOKEN='dapi...'")
            logger.error("    export DATABRICKS_HOST='your-workspace.databricks.com'")

        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
