
import os
from typing import Optional

import boto3
from botocore.exceptions import ClientError


class TigrisStorage:
    """S3-compatible object storage service using Tigris."""

    def __init__(self):
        self.bucket_name = os.getenv("TIGRIS_BUCKET_NAME")
        access_key = os.getenv("TIGRIS_ACCESS_KEY_ID")
        secret_key = os.getenv("TIGRIS_SECRET_ACCESS_KEY")

        endpoint_url = os.getenv(
            "TIGRIS_ENDPOINT_URL",
            "https://t3.storage.dev",
        )
        region = os.getenv("TIGRIS_REGION", "auto")

        if not all([self.bucket_name, access_key, secret_key]):
            raise RuntimeError(
                "Tigris configuration is incomplete. "
                "Check TIGRIS_BUCKET_NAME, TIGRIS_ACCESS_KEY_ID "
                "and TIGRIS_SECRET_ACCESS_KEY."
            )

        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )

    def upload_file(
        self,
        file_content: bytes,
        object_key: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload file bytes and return the stored object key."""

        self.client.put_object(
            Bucket=self.bucket_name,
            Key=object_key,
            Body=file_content,
            ContentType=content_type,
        )

        return object_key

    def download_file(self, object_key: str) -> bytes:
        """Download an object and return its bytes."""

        response = self.client.get_object(
            Bucket=self.bucket_name,
            Key=object_key,
        )

        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    def delete_file(self, object_key: str) -> None:
        """Delete an object from Tigris."""

        self.client.delete_object(
            Bucket=self.bucket_name,
            Key=object_key,
        )

    def file_exists(self, object_key: str) -> bool:
        """Check whether an object exists."""

        try:
            self.client.head_object(
                Bucket=self.bucket_name,
                Key=object_key,
            )
            return True

        except ClientError as error:
            status_code = error.response.get(
                "ResponseMetadata", {}
            ).get("HTTPStatusCode")

            if status_code == 404:
                return False

            raise
