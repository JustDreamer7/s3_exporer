import datetime as dt
from dataclasses import dataclass
from functools import partial
from typing import Literal

from humanize import naturalsize

from app.core.schema import S3ObjMeta


@dataclass
class ElementMeta:
    size: int
    last_modified: dt.datetime
    url: str

    def __post_init__(self):
        self.size_str: str = naturalsize(value=self.size, binary=True)
        self.last_modified: dt.datetime = self.last_modified + dt.timedelta(hours=3)


class TreeNode:
    def __init__(self, name, parent=None):
        self.name = name
        self.parent = parent
        self.children = {}
        self.metadata: ElementMeta | None = None

    def add_child(self, child_name):
        if child_name not in self.children:
            self.children[child_name] = TreeNode(child_name, self)
        return self.children[child_name]

    def sort_children(self, sort_by: Literal["alphabet", "size", "date"] = "alphabet", reverse: bool = False):
        if sort_by == "alphabet":
            self.children = dict(sorted(self.children.items(), key=lambda item: (not bool(item[1].children), item[0])))
        elif sort_by == "size":
            self.children = dict(
                sorted(self.children.items(),
                       key=lambda item: (bool(item[1].children) == reverse, item[1].metadata.size),
                       reverse=reverse))
        elif sort_by == "date":
            self.children = dict(
                sorted(self.children.items(),
                       key=lambda item: (bool(item[1].children) == reverse, item[1].metadata.last_modified),
                       reverse=reverse))
        for child in self.children.values():
            child.sort_children(sort_by=sort_by, reverse=reverse)

    @property
    def sorting_option(self):
        return {
            'алфавит': partial(self.sort_children, "alphabet"),
            'последнее изменение(возрастание)': partial(self.sort_children, "date", False),
            'последнее изменение(убывание)': partial(self.sort_children, "date", True),
            'размер файла(возрастание)': partial(self.sort_children, "size", False),
            'размер файла(убывание)': partial(self.sort_children, "size", True),
        }

    def get_full_path(self):
        path = []
        node = self
        while node:
            path.append(node.name)
            node = node.parent
        return "/".join(reversed(path))


def build_tree(meta: list[S3ObjMeta], s3_host: str, s3_bucket: str) -> TreeNode:
    root = TreeNode("root")
    for meta_item in meta:
        parts = meta_item.key.split("/")
        current_node = root
        for part in parts:
            if part:
                current_node = current_node.add_child(part)
                current_node.metadata = ElementMeta(meta_item.size, meta_item.last_modified,
                                                    f"{s3_host}/{s3_bucket}/{meta_item.key.removeprefix('/')}")
    return root
