import boto3

from app.config import Settings


def create_dynamodb_resource(settings: Settings):
    kwargs = {"region_name": settings.aws_region}
    if settings.dynamodb_endpoint:
        kwargs["endpoint_url"] = settings.dynamodb_endpoint
    return boto3.resource("dynamodb", **kwargs)
