import fitz
import os
import re
from collections import defaultdict
import tkinter as tk
from tkinter import filedialog

# 清理文件名非法字符，防止文件夹创建失败
def clean_name(name):
    if not name:
        return "未知分类"
    ban_chars = r'\/:*?"<>|'
    for c in ban_chars:
        name = name.replace(c, "")
    return name.strip()

# ===================== 配置区（按需切换） =====================
# 1=仅按县区拆分  2=仅按考点拆分  3=县区文件夹→考点文件夹二级目录
SPLIT_MODE = 3
OUTPUT_ROOT = "PDF拆分结果"
DEBUG = False  # 调试关闭，正常运行不打印冗余信息
# ==============================================================

# 弹窗选择PDF文件
try:
    root = tk.Tk()
    root.withdraw()
    INPUT_PDF = filedialog.askopenfilename(
        title="请选择30万页源PDF文件",
        filetypes=[("PDF文件", "*.pdf"), ("所有文件", "*.*")]
    )
    if not INPUT_PDF:
        print("未选择PDF文件，程序退出")
        exit()
    print(f"已选中文件：{INPUT_PDF}")
except Exception as e:
    print(f"文件选择窗口异常：{e}")
    exit()

# 创建总输出目录
os.makedirs(OUTPUT_ROOT, exist_ok=True)
group_map = defaultdict(list)

# 【修改点】正则同时匹配 县区: / 区县: / 考区: 三种标识，统一作为县区分组依据
reg_xianqu = re.compile(r"(县区|区县|考区):(.+)")
reg_kaodian = re.compile(r"考点:(.+)")

print("\n==== 第一阶段：分页读取PDF，提取县区、考点 ====")
try:
    with fitz.open(INPUT_PDF) as doc:
        total_page = doc.page_count
        print(f"PDF总页数：{total_page}")

        for page_idx in range(total_page):
            # 每5000页打印一次进度，避免黑屏卡死
            if page_idx % 5000 == 0:
                print(f"处理进度：{page_idx}/{total_page}")
            
            # 单页捕获异常，单页损坏不整体闪退
            try:
                page = doc[page_idx]
                full_text = page.get_text()
                xqmc = "未知县区"
                kdmc = "未知考点"

                # 提取县区：兼容三种前缀
                xq_match = reg_xianqu.search(full_text)
                if xq_match:
                    # 第2分组是冒号后面的内容
                    xqmc = xq_match.group(2).strip()
                
                # 提取考点
                kd_match = reg_kaodian.search(full_text)
                if kd_match:
                    kdmc = kd_match.group(1).strip()

                # 清洗名称
                xq_safe = clean_name(xqmc)
                kd_safe = clean_name(kdmc)

                # 根据模式生成分组键
                if SPLIT_MODE == 1:
                    key = xq_safe
                elif SPLIT_MODE == 2:
                    key = kd_safe
                else:
                    key = (xq_safe, kd_safe)
                group_map[key].append(page_idx)

            except Exception as page_err:
                print(f"警告：第{page_idx}页读取失败，跳过该页 | 错误：{page_err}")
                continue
except Exception as doc_err:
    print(f"打开PDF文件失败：{doc_err}")
    exit()

# 打印分组统计，直观查看识别结果
print("\n==== 分类汇总统计 ====")
if len(group_map) == 0:
    print("未识别到任何县区/考点数据，请核对PDF文本格式！")
    exit()
for key, page_list in group_map.items():
    if isinstance(key, tuple):
        print(f"县区：{key[0]} | 考点：{key[1]} | 页数：{len(page_list)}")
    else:
        print(f"分类：{key} | 页数：{len(page_list)}")

print("\n==== 第二阶段：批量生成拆分PDF文件 ====")
# 二次打开源PDF导出文件
try:
    with fitz.open(INPUT_PDF) as source_doc:
        if SPLIT_MODE == 1:
            # 模式1：只按县区拆分，PDF直接放在根目录
            for county, page_list in group_map.items():
                save_path = os.path.join(OUTPUT_ROOT, f"{county}.pdf")
                try:
                    new_pdf = fitz.open()
                    new_pdf.insert_pdf(source_doc, from_page=page_list[0], to_page=page_list[-1])
                    new_pdf.save(save_path, garbage=3, deflate=True)
                    new_pdf.close()
                    print(f"已生成：{county}.pdf 共{len(page_list)}页")
                except Exception as save_err:
                    print(f"文件生成失败【{county}】：{save_err}")

        elif SPLIT_MODE == 2:
            # 模式2：只按考点拆分
            for kd, page_list in group_map.items():
                save_path = os.path.join(OUTPUT_ROOT, f"{kd}.pdf")
                try:
                    new_pdf = fitz.open()
                    new_pdf.insert_pdf(source_doc, from_page=page_list[0], to_page=page_list[-1])
                    new_pdf.save(save_path, garbage=3, deflate=True)
                    new_pdf.close()
                    print(f"已生成：{kd}.pdf 共{len(page_list)}页")
                except Exception as save_err:
                    print(f"文件生成失败【{kd}】：{save_err}")

        elif SPLIT_MODE == 3:
            # 模式3：县区一级文件夹，内部创建考点二级文件夹，存放PDF
            for (county, kd), page_list in group_map.items():
                # 构建二级目录
                county_dir = os.path.join(OUTPUT_ROOT, county)
                exam_dir = os.path.join(county_dir, kd)
                os.makedirs(exam_dir, exist_ok=True)
                save_path = os.path.join(exam_dir, f"{kd}.pdf")
                try:
                    new_pdf = fitz.open()
                    new_pdf.insert_pdf(source_doc, from_page=page_list[0], to_page=page_list[-1])
                    new_pdf.save(save_path, garbage=3, deflate=True)
                    new_pdf.close()
                    print(f"生成目录：{county}/{kd}/{kd}.pdf | 页数：{len(page_list)}")
                except Exception as save_err:
                    print(f"文件生成失败【{county}/{kd}】：{save_err}")
except Exception as export_err:
    print(f"导出PDF过程发生异常：{export_err}")

# 完成提示
print(f"\n==================== 全部处理完成 ====================")
print(f"拆分文件存放目录：{os.path.abspath(OUTPUT_ROOT)}")
input("按回车键关闭程序...")