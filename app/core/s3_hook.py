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
        Хук для работы с S3 хранилищем
        :param aws_access_key_id: Ключ доступа до S3 хранилища.
        :param aws_secret_access_key: Секретный ключ S3 хранилища
        :param endpoint_url: Url host S3 хранилища
        :param verify: Включена ли верификация SSL, если включена, то передать путь до сертификата.
        :param region_name: Имя региона S3 bucket
        :param logger: Функция для вывода логов, по умолчанию print
        """
        self.config = S3HookConfig(aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key,
                                   endpoint_url=endpoint_url, verify=verify, region_name=region_name)
        self.logger = logger
        self.session = get_session()

    @asynccontextmanager
    async def get_client(self) -> AsyncIterator[S3Client]:
        async with self.session.create_client("s3", **asdict(self.config)) as client:
            yield client  # А надо ли в каждом методе создавать клиента или все-таки передавать его, как параметр?

    def check_status_code(self, response: dict) -> bool:
        """

        :param response: Ответ от сервера
        :return: True - код 200, False - код не 200
        """
        if 200 <= response['ResponseMetadata']['HTTPStatusCode'] < 300:
            return True
        self.logger(response)
        return False

    async def bucket_list(self, only_names: bool = True, **kwargs) -> list[str | dict]:
        """
        Вывести список информации о бакетах.
        :param only_names: Выводить только имена бакетов.
        :param kwargs: Доп. параметры в client.list_buckets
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
        Cоздание бакета в хранилище
        :param bucket_name: Название бакета
        :param acl: Права доступа для бакета
        :param kwargs: Доп. параметры в client.create_bucket
        :return: Ссылка на бакет, если он был создан или False если нет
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
        Удаление бакета из хранилища
        :param bucket_name: Название бакета
        :return: True - удален, False - не удален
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
        Проверка на наличие бакета в хранилище
        :param bucket_name: Название бакета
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
        Получить файл из хранилища
        :param bucket_name: Название бакета
        :param object_key: Путь до файла на хранилище
        :param save_to_file: Если нужно сохранить файл на компьютере - передайте путь к файлу
        :param kwargs: Доп. параметры в client.get_object
        :return: bytes - Если не нужно было сохранять файл на компьютере, True - если нужно было сохранять,
         False - если произошли ошибки при получении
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
        Загрузить файл на S3 хранилище
        :param bucket_name: Название бакета
        :param object_key: Путь до файла на хранилище
        :param path_to_content: Если нужно загрузить файл с компьютера - передайте путь до файла
        :param content: Информация загружаемая на хранилище. Используется если path_to_content=None
        :param acl: Права доступа к файлу
        :param kwargs: Доп. параметры в client.put_object
        :return: Ссылка на файл, если он был создан или False если нет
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
        Загрузить файл на S3 хранилище
        :param new_bucket_name: Название бакета
        :param new_object_key: Путь до файла на хранилище
        :param old_bucket_name: Название старого бакета
        :param old_object_key: Старый путь до файла на хранилище
        :param acl: Права доступа к файлу
        :param kwargs: Доп. параметры в client.put_object
        :return: Ссылка на файл, если он был создан или False если нет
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
        Удалить объект с S3 хранилища
        :param bucket_name: Название бакета
        :param object_key: Путь до файла на хранилище
        :param kwargs: Доп. параметры в client.delete_object
        :return: True - файл удален, False - произошли ошибки при удалении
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
        Удалить несколько файлов с S3 хранилища
        :param bucket_name: Название бакета
        :param prefix: Префикс ключа до объекта хранилища
        :param kwargs: Доп. параметры в client.list_objects
        :return: True - файлы удалены, False - произошли ошибки при удалении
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
        Получить содержимое нескольких файлов из S3 хранилища
        :param bucket_name: Название бакета
        :param prefix: Префикс ключа до объекта хранилища
        :param max_keys: Максимальное кол-во файлов для получения
        :param last_modified_date_from: Фильтр по дате модификации файла
        :param kwargs: Доп. параметры в client.list_objects
        :return: list[str] - контент объектов бакета, False - произошли ошибки при получении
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
        Получить названия нескольких файлов из S3 хранилища
        :param bucket_name: Название бакета
        :param prefix: Префикс ключа до объекта хранилища
        :param max_keys: Максимальное кол-во файлов для получения
        :param kwargs: Доп. параметры в client.list_objects
        :return: list[str] - названия объектов бакета, False - произошли ошибки при получении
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
        Получить мета информацию о нескольких файлах из S3 хранилища
        :param bucket_name: Название бакета
        :param prefix: Префикс ключа до объекта хранилища
        :param max_keys: Максимальное кол-во файлов для получения
        :param kwargs: Доп. параметры в client.list_objects
        :return: list[str] - названия объектов бакета, False - произошли ошибки при получении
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
        Обновить мета информацию о файле в S3 хранилище
        :param bucket_name: Название бакета
        :param object_key: Путь до файла на хранилище
        :param md: Словарь метаданных
        :param acl: Права доступа к файлу
        :param kwargs: Доп. параметры в client.head_object
        :return: Ссылка на файл, если он был создан или False если нет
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
        Получить мета информацию о файле из S3 хранилища
        :param bucket_name: Название бакета
        :param object_key: Путь до файла на хранилище
        :param kwargs: Доп. параметры в client.head_object
        :return: Ссылка на файл, если он был создан или False если нет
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
        Получить CORS о бакете в S3 хранилище
        :param bucket_name: Название бакета

        :return: Ссылка на файл, если он был создан или False если нет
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
