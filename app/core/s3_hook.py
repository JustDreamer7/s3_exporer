import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

import botocore.exceptions
from aiobotocore.session import get_session
from types_aiobotocore_s3.client import S3Client

from app.core.schema import S3HookConfig, S3ObjMeta


class S3Hook:
    def __init__(self, aws_access_key_id: str, aws_secret_access_key: str, endpoint_url: str,
                 verify: str | bool = False,
                 region_name: str = 'ru-1', logger: Any | None = print, **kwargs):
        """
        Hook for working with S3 storage
        :param aws_access_key_id: Access key to S3 storage.
        :param aws_secret_access_key: Secret key for S3 storage
        :param endpoint_url: S3 storage host URL
        :param verify: Whether SSL verification is enabled, if enabled, pass the path to the certificate.
        :param region_name: S3 bucket region name
        :param logger: Function for outputting logs, print by default
        """
        self.config = S3HookConfig(aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key,
                                   endpoint_url=endpoint_url, verify=verify, region_name=region_name)
        self.logger = logger
        self.session = get_session()

    @asynccontextmanager
    async def get_client(self) -> AsyncIterator[S3Client]:
        async with self.session.create_client("s3", **asdict(self.config)) as client:
            yield client  # Do I need to create a client in each method or pass it as a parameter?

    def check_status_code(self, response: dict) -> bool:
        """

        :param response: Server response
        :return: True - status code 200, False - status code not 200
        """
        if 200 <= response['ResponseMetadata']['HTTPStatusCode'] < 300:
            return True
        self.logger(response)
        return False

    async def bucket_list(self, only_names: bool = True, **kwargs) -> list[str | dict]:
        """
        List bucket information.
        :param only_names: Output only bucket names.
        :param kwargs: Additional parameters for client.list_buckets
        :return:
        """
        async with self.get_client() as client:
            client: S3Client  # Прописываем из-за бага pycharm, который не подсасывает типы
            response = await client.list_buckets(**kwargs)
            if only_names:
                return [bucket['Name'] for bucket in response.get('Buckets', [])]
            return response['Buckets']

    async def create_bucket(self, bucket_name: str, acl: str = 'public-read', **kwargs) -> str | bool:
        """
        Create a bucket in storage
        :param bucket_name: Bucket name
        :param acl: Access rights for the bucket
        :param kwargs: Additional parameters for client.create_bucket
        :return: Bucket link if it was created or False if not
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.create_bucket(ACL=acl, Bucket=bucket_name, **kwargs)
                return f'{self.config.endpoint_url}/{bucket_name}' if self.check_status_code(response) else False
            except client.exceptions.BucketAlreadyExists as err:
                self.logger(f"Bucket {bucket_name} already exists. {err}")
                return False

    async def delete_bucket(self, bucket_name: str) -> bool:
        """
        Delete bucket from storage
        :param bucket_name: Bucket name
        :return: True - deleted, False - not deleted
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.delete_bucket(Bucket=bucket_name)
                return self.check_status_code(response)
            except client.exceptions.NoSuchBucket as err:
                self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
                return False

    async def is_bucket_exist(self, bucket_name: str) -> bool:
        """
        Check for bucket existence in storage
        :param bucket_name: Bucket name
        :return:
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.head_bucket(Bucket=bucket_name)
                return self.check_status_code(response)
            except botocore.exceptions.ClientError as err:
                self.logger(f"Error occurred: {err}")
                return False

    async def get_object(self, bucket_name: str, object_key: str, save_to_file: str | None = None,
                         **kwargs) -> bytes | bool:
        """
        Get file from storage
        :param bucket_name: Bucket name
        :param object_key: Path to file in storage
        :param save_to_file: If you need to save the file to computer - pass the file path
        :param kwargs: Additional parameters for client.get_object
        :return: bytes - If no need to save file to computer, True - if needed to save,
         False - if errors occurred during retrieval
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.get_object(
                    Bucket=bucket_name,
                    Key=object_key,
                    **kwargs)
                s3_object_body = response.get('Body')
                content = await s3_object_body.read()
                if save_to_file is None:
                    return content
                with open(save_to_file, 'wb') as file:
                    file.write(content)
                return True
            except (client.exceptions.NoSuchKey, client.exceptions.NoSuchBucket) as err:
                self.logger(f"Error occurred: {err}")
                return False

    async def upload_object(self, bucket_name: str, object_key: str, path_to_content: str | Path | None = None,
                            content: bytes | None = None,
                            acl: str | None = 'public-read', **kwargs) -> str | bool:
        """
        Upload file to S3 storage
        :param bucket_name: Bucket name
        :param object_key: Path to file in storage
        :param path_to_content: If you need to upload file from computer - pass the file path
        :param content: Information to upload to storage. Used if path_to_content=None
        :param acl: File access rights
        :param kwargs: Additional parameters for client.put_object
        :return: File link if it was created or False if not
        """
        request = {
                      'Bucket': bucket_name,
                      'Key': object_key,
                      'ACL': acl
                  } | kwargs
        if path_to_content is not None:
            request.update({'Body': open(path_to_content, 'rb')})
        elif content is not None:
            request.update({'Body': content})
        try:
            async with self.get_client() as client:
                client: S3Client
                response = await client.put_object(**request)
            return f'{self.config.endpoint_url}/{bucket_name}/{object_key}' if self.check_status_code(
                response) else False
        except client.exceptions.NoSuchBucket as err:
            self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
            return False

    async def copy_object(self, new_bucket_name: str, new_object_key: str,
                          old_bucket_name: str, old_object_key: str,
                          acl: str | None = 'public-read', **kwargs) -> str | bool:
        """
        Copy file in S3 storage
        :param new_bucket_name: New bucket name
        :param new_object_key: Path to file in storage
        :param old_bucket_name: Old bucket name
        :param old_object_key: Old path to file in storage
        :param acl: File access rights
        :param kwargs: Additional parameters for client.put_object
        :return: File link if it was created or False if not
        """
        request = {
                      'Bucket': new_bucket_name,
                      'Key': new_object_key,
                      'CopySource': {
                          'Bucket': old_bucket_name,
                          'Key': old_object_key
                      },
                      'ACL': acl,
                      'MetadataDirective': 'COPY'
                  } | kwargs
        try:
            async with self.get_client() as client:
                client: S3Client
                response = await client.copy_object(**request)
            return f'{self.config.endpoint_url}/{new_bucket_name}/{new_object_key}' if self.check_status_code(
                response) else False
        except client.exceptions.NoSuchBucket as err:
            self.logger(f"Bucket {old_bucket_name} or {new_bucket_name} doesn't exist. {err}")
            return False
        except client.exceptions.NoSuchKey as err:
            self.logger(f"Key {old_object_key} in bucket {old_bucket_name} doesn't exist. {err}")
            return False

    async def delete_object(self, bucket_name: str, object_key: str, **kwargs) -> bool:
        """
        Delete object from S3 storage
        :param bucket_name: Bucket name
        :param object_key: Path to file in storage
        :param kwargs: Additional parameters for client.delete_object
        :return: True - file deleted, False - errors occurred during deletion
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.delete_object(
                    Bucket=bucket_name,
                    Key=object_key,
                    **kwargs
                )
                return self.check_status_code(response)
            except (client.exceptions.NoSuchKey, client.exceptions.NoSuchBucket) as err:
                self.logger(f"Error occurred: {err}")
                return False

    async def delete_bucket_objects(self, bucket_name: str, prefix: str = '', **kwargs) -> bool:
        """
        Delete multiple files from S3 storage
        :param bucket_name: Bucket name
        :param prefix: Prefix for object key in storage
        :param kwargs: Additional parameters for client.list_objects
        :return: True - files deleted, False - errors occurred during deletion
        """
        async with self.get_client() as client:
            try:
                response = await client.list_objects(
                    Bucket=bucket_name, Prefix=prefix, **kwargs)
                for obj in response.get('Contents', []):
                    await client.delete_object(
                        Bucket=bucket_name,
                        Key=obj.get('Key'))
                return True
            except client.exceptions.NoSuchBucket as err:
                self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
                return False

    async def get_bucket_objects(self, bucket_name: str, prefix: str = '', max_keys: int = 1000,
                                 last_modified_date_from: dt.date | None = None, **kwargs) -> list[Any] | bool:
        """
        Get content of multiple files from S3 storage
        :param bucket_name: Bucket name
        :param prefix: Prefix for object key in storage
        :param max_keys: Maximum number of files to retrieve
        :param last_modified_date_from: Filter by file modification date
        :param kwargs: Additional parameters for client.list_objects
        :return: list[str] - bucket objects content, False - errors occurred during retrieval
        """
        async with self.get_client() as client:
            client: S3Client
            files = []
            try:
                response = await client.list_objects(
                    Bucket=bucket_name, Prefix=prefix, MaxKeys=max_keys, **kwargs)
                for obj in response.get('Contents', []):
                    file_obj = await client.get_object(
                        Bucket=bucket_name,
                        Key=obj.get('Key'))
                    if last_modified_date_from is None or file_obj['LastModified'].date() >= last_modified_date_from:
                        files.append(file_obj.get('Body').read())
                return files
            except client.exceptions.NoSuchBucket as err:
                self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
                return False

    async def get_bucket_object_keys(self, bucket_name: str, prefix: str = '',
                                     max_keys: int = 1000, **kwargs) -> list[str] | bool:
        """
        Get names of multiple files from S3 storage
        :param bucket_name: Bucket name
        :param prefix: Prefix for object key in storage
        :param max_keys: Maximum number of files to retrieve
        :param kwargs: Additional parameters for client.list_objects
        :return: list[str] - bucket object names, False - errors occurred during retrieval
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.list_objects(
                    Bucket=bucket_name, Prefix=prefix, MaxKeys=max_keys, **kwargs)
                return [obj.get('Key') for obj in response.get('Contents', [])]
            except client.exceptions.NoSuchBucket as err:
                self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
                return False

    async def get_bucket_objects_meta(self, bucket_name: str, prefix: str = '',
                                      max_keys: int = 1000, **kwargs) -> list[S3ObjMeta] | bool:
        """
        Get metadata about multiple files from S3 storage
        :param bucket_name: Bucket name
        :param prefix: Prefix for object key in storage
        :param max_keys: Maximum number of files to retrieve
        :param kwargs: Additional parameters for client.list_objects
        :return: list[S3ObjMeta] - bucket object names, False - errors occurred during retrieval
        """
        async with self.get_client() as client:
            client: S3Client
            try:
                response = await client.list_objects(
                    Bucket=bucket_name, Prefix=prefix, MaxKeys=max_keys, **kwargs)
                return [S3ObjMeta(key=obj.get('Key'), size=obj.get('Size'), last_modified=obj.get('LastModified')) for
                        obj in response.get('Contents', [])]
            except client.exceptions.NoSuchBucket as err:
                self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
                return False

    async def update_object_metadata(self, bucket_name: str, object_key: str, md: dict,
                                     acl: str | None = 'public-read', **kwargs) -> str | bool:
        """
        Update metadata about file in S3 storage
        :param bucket_name: Bucket name
        :param object_key: Path to file in storage
        :param md: Metadata dictionary
        :param acl: File access rights
        :param kwargs: Additional parameters for client.head_object
        :return: File link if it was created or False if not
        """
        request = {
                      'Bucket': bucket_name,
                      'Key': object_key,
                      'ACL': acl,
                      'CopySource': {
                          'Bucket': bucket_name,
                          'Key': object_key
                      },
                      'MetadataDirective': 'REPLACE'
                  } | kwargs
        try:
            async with self.get_client() as client:
                client: S3Client
                response = await client.head_object(Bucket=bucket_name, Key=object_key, **kwargs)
                existing_md = response.get('Metadata', {})
                merged_md = existing_md | md
                request['Metadata'] = merged_md
                response = await client.copy_object(**request)

            return f'{self.config.endpoint_url}/{bucket_name}/{object_key}' if self.check_status_code(
                response) else False
        except client.exceptions.NoSuchBucket as err:
            self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
            return False
        except client.exceptions.NoSuchKey as err:
            self.logger(f"Key {object_key} in bucket {bucket_name} doesn't exist. {err}")
            return False

    async def get_object_metadata(self, bucket_name: str, object_key: str, **kwargs) -> S3ObjMeta | bool:
        """
        Get metadata about file from S3 storage
        :param bucket_name: Bucket name
        :param object_key: Path to file in storage
        :param kwargs: Additional parameters for client.head_object
        :return: File link if it was created or False if not
        """
        try:
            async with self.get_client() as client:
                client: S3Client
                response = await client.head_object(Bucket=bucket_name, Key=object_key, **kwargs)
                return S3ObjMeta(
                    key=object_key,
                    size=response.get('ContentLength'),
                    last_modified=response.get('LastModified'),
                    metadata=response.get('Metadata')
                )
        except client.exceptions.NoSuchBucket as err:
            self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
            return False
        except client.exceptions.NoSuchKey as err:
            self.logger(f"Key {object_key} in bucket {bucket_name} doesn't exist. {err}")
            return False

    async def get_bucket_cors(self, bucket_name: str):
        """
        Get CORS for bucket in S3 storage
        :param bucket_name: Bucket name

        :return: File link if it was created or False if not
        """
        try:
            async with self.get_client() as client:
                client: S3Client
                response = await client.get_bucket_cors(Bucket=bucket_name)
                return response['CORSRules']
        except client.exceptions.NoSuchBucket as err:
            self.logger(f"Bucket {bucket_name} doesn't exist. {err}")
            return False
        except Exception as err:
            self.logger(f"Something goes wrong: {err}")
            return False
