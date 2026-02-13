import boto3

from app.config import Settings


class S3Client:
    def __init__(self, settings: Settings):
        self.settings = settings
        kwargs = {"region_name": settings.aws_region}
        if settings.is_local:
            # For local dev, we use moto or a stub — boto3 calls will work
            # as long as the bucket exists in the mock
            pass
        self._client = boto3.client("s3", **kwargs)
        self.data_bucket = settings.data_bucket

    def generate_presigned_upload_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in: int = 3600,
        bucket: str | None = None,
    ) -> str:
        return self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": bucket or self.data_bucket,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )

    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: int = 3600,
        bucket: str | None = None,
    ) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": bucket or self.data_bucket,
                "Key": key,
            },
            ExpiresIn=expires_in,
        )

    def upload_bytes(
        self,
        key: str,
        body: bytes,
        content_type: str = "application/octet-stream",
        bucket: str | None = None,
    ) -> None:
        self._client.put_object(
            Bucket=bucket or self.data_bucket,
            Key=key,
            Body=body,
            ContentType=content_type,
        )

    def get_object(self, key: str, bucket: str | None = None) -> bytes:
        response = self._client.get_object(
            Bucket=bucket or self.data_bucket,
            Key=key,
        )
        return response["Body"].read()

    def object_exists(self, key: str, bucket: str | None = None) -> bool:
        try:
            self._client.head_object(
                Bucket=bucket or self.data_bucket,
                Key=key,
            )
            return True
        except self._client.exceptions.ClientError:
            return False
