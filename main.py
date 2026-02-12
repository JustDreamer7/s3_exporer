import base64
import uuid
from functools import partial

import streamlit as st
import streamlit.components.v1 as components
from streamlit_extras.add_vertical_space import add_vertical_space

from app.config import get_config
from app.core.s3_hook import S3Hook
from app.core.schema import S3ObjMeta
from app.core.tree_node import TreeNode, build_tree
from app.styles import CSS_STYLES


class S3Explorer:
    PREFIX = "root/"
    SORT_OPTION = "алфавит"

    def __init__(self):
        self.__config = get_config()
        self.add_selectbox = st.sidebar.selectbox(
            "Choose s3:", (e for e in self.__config.keys()), on_change=self.hide_selected_file
        )
        self._s3_client: S3Hook | None = None
        self.bucket: str | None = None
        self.file_to_upload: dict[str, bytes] | None = None

    @property
    def s3_client(self) -> S3Hook:
        return self._s3_client

    @s3_client.setter
    def s3_client(self, value: S3Hook):
        self._s3_client = value

    @staticmethod
    def __download_file(data: bytes, file_name: str):
        b64 = base64.b64encode(data).decode()
        id_link = "_" + str(uuid.uuid4())

        components.html(
            f"""
            <html>
                <body>
                    <a href="data:application/octet-stream;base64,{b64}" download="{file_name}" id="{id_link}"></a>
                    <script>
                        window.onload = function () {{
                            document.getElementById('{id_link}').click();
                        }};
                    </script>
                </body>
            </html>
            """,
            height=0,
            width=0,
        )

    def add_to_upload_list(self, path: str = ""):
        files_to_upload = st.file_uploader(
            label="Выберите файлы для загрузки",
            accept_multiple_files=True,
            key=f"uploaded_file_{st.session_state.get('uploaded_file', 0)}",
        )
        path = path.removeprefix(self.PREFIX)
        path = path.removeprefix("/")
        path = path + "/" if path else path
        self.file_to_upload = {f"{path}{file.name}": file.read() for file in files_to_upload}

    async def upload_files(self):
        results: tuple[str | Exception] = await asyncio.gather(
            *[
                self.s3_client.upload_object(bucket_name=self.bucket, object_key=path, content=data)
                for path, data in self.file_to_upload.items()
            ],
            return_exceptions=True,
        )
        successful_results = [res.rsplit("/", 1) for res in results if not isinstance(res, Exception)]
        st.session_state["uploaded_file"] = uuid.uuid4()
        if len(successful_results) == len(self.file_to_upload.keys()) != 0:
            st.success("Файл(ы) успешно загружен(ы)")
        # st.rerun()

    async def delete_file(self, path: str):
        result = await self.s3_client.delete_object(bucket_name=self.bucket, object_key=path)
        if not result:
            st.error("Не удалось удалить файл")
        else:
            self.hide_selected_file()
            st.rerun()

    async def download_file(self, path: str, name: str):
        bytes_data = await self.s3_client.get_object(bucket_name=self.bucket, object_key=path)
        if not bytes_data:
            st.error("Не удалось скачать файл")
        self.__download_file(data=bytes_data, file_name=name)

    # @st.cache_data
    async def display_tree(self, node, level=0, search_name: str = ""):
        if node.children:
            col1, col2, col3 = st.columns([4, 1, 1])
            with col1:
                is_expanded = st.checkbox(
                    f"{'&emsp;' * level}📁 {node.name}", value=False, key=f"folder_{node.get_full_path()}"
                )
            with col3:
                st.button(
                    "📋",
                    key=f"copy_{node.get_full_path()}",
                    on_click=partial(self.copy_to_upload_textbox, node.get_full_path()),
                )
            if is_expanded:
                for child in node.children.values():
                    await self.display_tree(child, level + 1, search_name=search_name)
        else:
            if search_name.lower() in node.name.lower():
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.button(
                        label=f"{'&emsp;' * (level + 1)}&nbsp;&nbsp;&nbsp;📄 {node.name}",
                        key=f"tree_elem_{node.get_full_path()}",
                        type="tertiary",
                        on_click=partial(self.change_tree_session_state, node),
                    )
                with col2:
                    st.write(node.metadata.size_str)
                with col3:
                    st.write(node.metadata.last_modified.strftime("%Y-%m-%d %H:%M:%S"))

    @staticmethod
    def change_tree_session_state(node: TreeNode):
        st.session_state["selected_file"] = node

    @staticmethod
    def copy_to_upload_textbox(path: str):
        st.session_state["selected_folder"] = path

    @staticmethod
    def hide_selected_file():
        st.session_state.selected_file = None

    async def display_tree_info(self, node: TreeNode):
        with st.sidebar:
            st.write(f"### Файл: {node.name}")
            st.write(f"**Путь:** *{node.get_full_path().removeprefix(self.PREFIX)}*")
            st.write(f"**Ccылка:** `{node.metadata.url}`")

            if st.button("💾 Скачать файл"):
                await self.download_file(node.get_full_path().removeprefix(self.PREFIX), node.name)
            if st.button("🗑️ Удалить файл"):
                await self.delete_file(node.get_full_path().removeprefix(self.PREFIX))

    async def run(self):
        st.markdown(CSS_STYLES, unsafe_allow_html=True)
        if self.add_selectbox:
            config = self.__config[self.add_selectbox]
            self.bucket = config["bucket"]
            self.s3_client = S3Hook(**{k: v for k, v in config.items() if k != "bucket"})
            paths: list[S3ObjMeta] = asyncio.run(self.s3_client.get_bucket_objects_meta(bucket_name=self.bucket))
            root = build_tree(
                paths, self.__config[self.add_selectbox]["endpoint_url"], self.__config[self.add_selectbox]["bucket"]
            )

            col1, col2, _ = st.columns([2, 2, 3])
            with col1:
                search_name = st.text_input("Поиск по имени файла", "", key="search_input")
            with col2:
                self.SORT_OPTION = st.selectbox(label="Сортировать по:", options=list(root.sorting_option.keys()))
            with st.sidebar:
                folder_path = st.session_state.get("selected_folder", "")
                add_vertical_space(3)
                upload_path = st.text_input("Путь для загрузки файла", value=folder_path)
                self.add_to_upload_list(upload_path)
                if st.button("📎 Загрузить файл"):
                    await self.upload_files()
                add_vertical_space(3)

            with st.container():
                root.sorting_option[self.SORT_OPTION]()
                await self.display_tree(node=root, search_name=search_name)
            if st.session_state.get("selected_file", None) is not None:
                await self.display_tree_info(st.session_state.get("selected_file", None))


if __name__ == "__main__":
    import asyncio

    st.set_page_config(page_title="S3 Explorer")
    explorer = S3Explorer()
    asyncio.run(explorer.run())
