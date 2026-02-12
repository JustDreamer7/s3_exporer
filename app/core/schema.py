import datetime as dt
from dataclasses import dataclass


@dataclass
class S3HookConfig:
    aws_access_key_id: str
    aws_secret_access_key: str
    endpoint_url: str
    verify: str | bool
    region_name: str | None = 'ru-1'


@dataclass
class S3ObjMeta:
    key: str
    size: int
    last_modified: dt.datetime
    metadata: dict | None = None
