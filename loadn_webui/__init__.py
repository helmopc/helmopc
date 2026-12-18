"""兼容壳：`loadn_webui` 即 `helmopc_webui`（同一模块对象；0.8.x 过渡，v1.0 移除）。

项目 2026-12 由 loadn 更名为 HelmOPC，正式包名 `helmopc_webui`。老脚本 `from loadn_webui.x import y`
照常可用；新代码请直接用 `helmopc_webui`。导入本壳时发一次 DeprecationWarning。
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import warnings

warnings.warn("import loadn_webui 已弃用：请改用 helmopc_webui（v1.0 移除）", DeprecationWarning, stacklevel=2)
_target = importlib.import_module("helmopc_webui")
__path__ = list(getattr(_target, "__path__", []))
__version__ = getattr(_target, "__version__", "")
sys.modules[__name__] = _target          # `import loadn_webui` 返回的就是 helmopc_webui


class _AliasLoader(importlib.abc.Loader):
    """把 `loadn_webui.sub` 解析为已存在的 `helmopc_webui.sub` 模块对象（不重复执行，类型同一）。

    get_code/get_source 转发给真模块的 loader：`python -m loadn_webui serve` 走 runpy，对
    `loadn_webui.__main__` 要先取代码再执行——没有 get_code 就是 AttributeError（v0.9.1 生产
    首启即崩，升级被 healthcheck 回滚）。"""

    def __init__(self, new: str) -> None:
        self.new = new

    def _real_loader(self):
        real = importlib.import_module(self.new)
        return getattr(real, "__loader__", None)

    def create_module(self, spec):
        return importlib.import_module(self.new)

    def exec_module(self, module) -> None:  # 已执行过
        pass

    def get_filename(self, fullname):
        loader = self._real_loader()
        return loader.get_filename(self.new) if loader is not None and hasattr(loader, "get_filename") else None

    def get_code(self, fullname):
        loader = self._real_loader()
        return loader.get_code(self.new) if loader is not None and hasattr(loader, "get_code") else None

    def get_source(self, fullname):
        loader = self._real_loader()
        return loader.get_source(self.new) if loader is not None and hasattr(loader, "get_source") else None


class _AliasFinder(importlib.abc.MetaPathFinder):
    prefix = "loadn_webui."

    def find_spec(self, name, path=None, target=None):
        if name.startswith(self.prefix):
            new = "helmopc_webui." + name[len(self.prefix):]
            try:
                spec = importlib.util.find_spec(new)
            except (ImportError, AttributeError, ValueError):
                return None
            if spec is None:
                return None
            return importlib.util.spec_from_loader(name, _AliasLoader(new))


sys.meta_path.insert(0, _AliasFinder())
