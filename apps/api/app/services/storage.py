import boto3
from app.core.config import settings as cfg
from botocore.config import Config
from botocore.exceptions import ClientError


class PrivateStore:
    def __init__(self):
        self.bucket = cfg.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=str(cfg.s3_endpoint_url),
            region_name=cfg.s3_region,
            aws_access_key_id=cfg.s3_access_key_id.get_secret_value(),
            aws_secret_access_key=cfg.s3_secret_access_key.get_secret_value(),
            config=Config(
                connect_timeout=2,
                read_timeout=5,
                retries={"max_attempts": 1},
                s3={"addressing_style": "path"},
            ),
        )

    def check(self):
        self.client.head_bucket(Bucket=self.bucket)

    def put(self, key, stream):
        self.client.upload_fileobj(stream, self.bucket, key)

    def discard(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def read(self, key):
        stream = self.client.get_object(Bucket=self.bucket, Key=key)["Body"]
        try:
            yield from stream.iter_chunks(65536)
        finally:
            stream.close()


store = PrivateStore()
if __name__ == "__main__":
    if cfg.s3_endpoint_url.host not in {"localhost", "127.0.0.1"}:
        raise SystemExit("Local bootstrap only")
    try:
        store.check()
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        store.client.create_bucket(Bucket=store.bucket)
