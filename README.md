# PaperShelf · 文献库

一款 Windows 本地 PDF 文献管理工具。用目录决定文件放在哪里，用项目和标签把同一篇论文归到多个课题。初次启动是空库，所有研究方向由你自己创建。

**[下载 Windows 64 位便携版](https://github.com/han43-fwd165/PaperShelf/releases/latest/download/PaperShelf-Windows-x64.zip)** · [中文使用说明](先读我%20-%20使用说明.txt) · [版本记录](https://github.com/han43-fwd165/PaperShelf/releases)

## 第一次使用

1. 解压整个 ZIP 到有写入权限的文件夹，双击 `文献库.exe`。无需安装 Python，默认浏览器会打开本机页面。
2. 点「新建目录」，建立研究方向和子目录。需要自动分类时，给子目录填写题名关键词，每行一个。
3. 点「导入文献」→「打开待导入」，复制 PDF 进去，再点「更新文献库」。程序会移动并重命名导入的文件，初次使用建议先用副本试一下。
4. 点「编辑标签」给文献添加项目或标签。修改会自动保存在本机。用完点「退出程序」。

## 整理和查找

| 你想做什么 | 在哪里操作 |
| --- | --- |
| 查找文献 | 按 `/` 搜索题名、作者、DOI、项目或标签，也能按年份和类型筛选 |
| 打开或引用原文 | 点击题名打开 PDF，优先使用已登记的 Adobe 阅读器。点「复制路径」获取本机绝对路径 |
| 核对归档结果 | 同篇正式版优先，预印本放到「待发表」，重复来件放到「重复与旧版本」 |
| 补充书目信息 | 在「待核对」里补全题名、年份、作者和来源。扫描件和中文题名可能需要手动核对 |
| 恢复误删文献 | 从「垃圾箱」恢复到原目录 |
| 导出清单 | 点「导出文献清单」保存 CSV |

## 隐私和备份

文献、目录、标签和收藏保存在程序旁的 `我的文献库` 文件夹里。浏览器只是操作界面。程序只在本机地址 `127.0.0.1` 提供网页。默认开启联网核对，会向 Crossref 或 arXiv 发送文献编号查询书目信息，不上传 PDF。若需离线使用，在更新前取消勾选「联网核对」。

换电脑或备份时，先退出程序，再把整个 `我的文献库` 连同程序一起复制。分享软件时只转发原始 ZIP。Windows 便携版未签名。

## 从源码运行

在 Windows x64 上安装 Python 3.13，进入源码目录后，在 PowerShell 中执行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 portable.py
```

## 测试和打包

测试在临时目录里使用自动生成的空白 PDF。构建脚本只打包程序、使用说明和许可文件。生成的压缩包位于 `dist\PaperShelf-Windows-x64.zip`。

```powershell
.\.venv\Scripts\python.exe test_app.py
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.20.0
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe test_app.py .\dist\文献库.exe
```

## 许可

项目源码使用 [MIT 许可](LICENSE)。随 Windows 版本分发的组件按各自的[第三方许可](第三方组件许可.txt)提供。
