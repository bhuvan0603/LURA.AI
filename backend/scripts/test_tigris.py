
import os
import sys
import uuid
from pathlib import Path

import boto3
from dotenv import load_dotenv
from botocore.exceptions import ClientError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

ACCESS_KEY = os.getenv("TIGRIS_ACCESS_KEY_ID")
SECRET_KEY = os.getenv("TIGRIS_SECRET_ACCESS_KEY")
BUCKET_NAME = os.getenv("TIGRIS_BUCKET_NAME")
ENDPOINT_URL = os.getenv("TIGRIS_ENDPOINT_URL", "https://t3.storage.dev")
REGION = os.getenv("TIGRIS_REGION", "auto")


def main():
    print("Testing Tigris file operations...")

    if not all([ACCESS_KEY, SECRET_KEY, BUCKET_NAME]):
        print("Missing Tigris environment variables.")
        sys.exit(1)

    client = boto3.client(
        "s3",
        endpoint_url=ENDPOINT_URL,
        region_name=REGION,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
    )

    test_key = f"lura-connection-test-{uuid.uuid4().hex}.txt"
    test_content = b"LURA Tigris upload, download and delete test."

    try:
        # 1. Upload
        client.put_object(
            Bucket=BUCKET_NAME,
            Key=test_key,
            Body=test_content,
            ContentType="text/plain",
        )
        print("Upload: SUCCESS")

        # 2. Download and verify
        response = client.get_object(
            Bucket=BUCKET_NAME,
            Key=test_key,
        )
        downloaded_content = response["Body"].read()

        if downloaded_content != test_content:
            raise RuntimeError("Downloaded content does not match.")

        print("Download and verification: SUCCESS")

    except Exception as error:
        print("File operation failed:", type(error).__name__)
        sys.exit(1)

    finally:
        # 3. Clean up the temporary object
        try:
            client.delete_object(Bucket=BUCKET_NAME, Key=test_key)
            print("Cleanup: SUCCESS")
        except Exception as error:
            print("Cleanup failed:", type(error).__name__)

    print("All Tigris file operations completed.")


if __name__ == "__main__":
    main()
