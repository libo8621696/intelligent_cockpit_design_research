#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将智能驾驶舱交互设计工具开发架构.md 转换为 docx 文档
"""

import re
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

def set_cell_border(cell, **kwargs):
    """设置表格单元格边框"""
    tc = cell._tc
    tcPr = tc.find(qn('w:tcPr'))
    if tcPr is None:
        tcPr = element = docx.oxml.OxmlElement('w:tcPr')
        tc.append(tcPr)

    tcBorders = tcPr.find(qn('w:tcBorders'))
    if tcBorders is None:
        tcBorders = docx.oxml.OxmlElement('w:tcBorders')
        tcPr.append(tcBorders)

    for edge in ('top', 'left', 'bottom', 'right'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = f'w:{edge}'
            elem = tcBorders.find(qn(tag))
            if elem is None:
                elem = docx.oxml.OxmlElement(tag)
                tcBorders.append(elem)
            for key in edge_data:
                elem.set(qn(key), str(edge_data[key]))

def create_table_with_borders(doc, rows, cols, widths=None):
    """创建带边框的表格"""
    import docx.oxml
    table = doc.add_table(rows=rows, cols=cols)
    table.style = 'Table Grid'

    if widths:
        for i, width in enumerate(widths):
            table.columns[i].width = width

    return table

def parse_markdown_to_docx(md_content, output_path):
    """将 Markdown 内容转换为 docx 文档"""

    doc = Document()

    # 设置中文字体
    doc.styles['Normal'].font.name = '宋体'
    doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    # 设置标题样式
    for i in range(1, 7):
        style = doc.styles[f'Heading {i}']
        style.font.name = '黑体'
        style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
        style.font.color.rgb = RGBColor(0, 0, 0)

    # 标题 1: 加大字号
    doc.styles['Heading 1'].font.size = Pt(18)
    doc.styles['Heading 1'].font.bold = True
    # 标题 2
    doc.styles['Heading 2'].font.size = Pt(16)
    doc.styles['Heading 2'].font.bold = True
    # 标题 3
    doc.styles['Heading 3'].font.size = Pt(14)
    doc.styles['Heading 3'].font.bold = True

    lines = md_content.split('\n')
    i = 0

    # 文档标题
    title = "智能驾驶舱交互设计工具原型架构说明文件"
    heading = doc.add_heading(title, 0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].font.size = Pt(22)
    heading.runs[0].font.bold = True
    heading.runs[0].font.name = '黑体'
    heading.runs[0]._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

    # 添加文档信息
    doc_info = "KT 编号：KT2006005 | 技术名称：智能驾驶舱交互设计技术"
    p = doc.add_paragraph(doc_info)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(10)
    p.runs[0].font.color.rgb = RGBColor(100, 100, 100)

    doc_info2 = "攻关周期：2024 年 12 月 ~ 2030 年 12 月 | 承担单位：北京民用飞机技术研究中心"
    p = doc.add_paragraph(doc_info2)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(10)
    p.runs[0].font.color.rgb = RGBColor(100, 100, 100)

    doc.add_paragraph()  # 空行

    current_header = ""
    in_code_block = False
    code_block_content = []
    in_table = False
    table_rows = []
    table_header = None

    while i < len(lines):
        line = lines[i].strip()

        # 跳过空行
        if not line:
            if in_code_block:
                in_code_block = False
                code_block_content = []
            i += 1
            continue

        # 处理代码块
        if line.startswith('```'):
            if in_code_block:
                # 输出代码块
                if code_block_content:
                    code_text = '\n'.join(code_block_content)
                    # 添加代码块到文档（作为带格式文本）
                    p = doc.add_paragraph()
                    run = p.add_run(code_text)
                    run.font.name = 'Consolas'
                    run.font.size = Pt(9)
                    # 设置灰色背景
                    p.paragraph_format.left_indent = Pt(20)
                in_code_block = False
                code_block_content = []
            else:
                in_code_block = True
                code_block_content = []
            i += 1
            continue

        if in_code_block:
            code_block_content.append(line)
            i += 1
            continue

        # 处理水平分隔线
        if line.startswith('---'):
            doc.add_paragraph()
            i += 1
            continue

        # 处理标题
        if line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            title_text = line[level:].strip()
            if level == 1:
                doc.add_heading(title_text, level=1)
            elif level == 2:
                doc.add_heading(title_text, level=2)
            elif level == 3:
                doc.add_heading(title_text, level=3)
            elif level == 4:
                doc.add_heading(title_text, level=4)
            current_header = title_text
            i += 1
            continue

        # 处理表格
        if '|' in line:
            # 解析表格行
            cells = [cell.strip() for cell in line.split('|')[1:-1]]
            if len(cells) >= 2:
                if not in_table:
                    in_table = True
                    table_rows = []
                # 检查是否为表头（包含 ---）
                if all('---' in cell for cell in cells):
                    # 这是分隔行，跳过
                    i += 1
                    continue
                table_rows.append(cells)
                i += 1
                continue
            else:
                in_table = False
                table_rows = []

        # 如果之前在处理表格，现在遇到非表格行，创建表格
        if in_table and table_rows:
            # 创建表格
            num_cols = max(len(row) for row in table_rows)
            table = create_table_with_borders(doc, len(table_rows), num_cols)

            for row_idx, row_data in enumerate(table_rows):
                row = table.rows[row_idx]
                for col_idx, cell_text in enumerate(row_data):
                    if col_idx < len(row.cells):
                        row.cells[col_idx].text = cell_text
                        # 表头加粗
                        if row_idx == 0:
                            for paragraph in row.cells[col_idx].paragraphs:
                                for run in paragraph.runs:
                                    run.font.bold = True

            in_table = False
            table_rows = []
            i += 1
            continue

        # 处理引用块
        if line.startswith('>'):
            quote_text = line[1:].strip()
            p = doc.add_paragraph()
            run = p.add_run(quote_text)
            p.paragraph_format.left_indent = Pt(36)
            run.font.italic = True
            i += 1
            continue

        # 处理列表项
        if line.startswith('- ') or line.startswith('* '):
            list_item = line[2:].strip()
            p = doc.add_paragraph(list_item, style='List Bullet')
            i += 1
            continue

        # 处理有序列表
        ordered_match = re.match(r'^(\d+)\. ', line)
        if ordered_match:
            list_item = line[ordered_match.end():].strip()
            p = doc.add_paragraph(list_item, style='List Number')
            i += 1
            continue

        # 处理加粗文本
        bold_pattern = re.compile(r'\*\*(.+?)\*\*')
        if bold_pattern.search(line):
            parts = bold_pattern.split(line)
            p = doc.add_paragraph()
            for j, part in enumerate(parts):
                if j % 2 == 1:  # 加粗部分
                    run = p.add_run(part)
                    run.font.bold = True
                else:
                    if part.strip():
                        p.add_run(part)
            i += 1
            continue

        # 处理普通段落
        if line:
            doc.add_paragraph(line)

        i += 1

    # 保存文档
    doc.save(output_path)
    print(f"文档已保存到：{output_path}")

def main():
    # 读取 Markdown 文件
    md_file = '/data_SSD_21T/users/libo/Project/ds_v4_test/claude_code_cockpit_0513/智能驾驶舱交互设计工具开发架构.md'
    output_file = '/data_SSD_21T/users/libo/Project/ds_v4_test/claude_code_cockpit_0513/智能驾驶舱交互设计工具原型架构说明文件.docx'

    with open(md_file, 'r', encoding='utf-8') as f:
        md_content = f.read()

    parse_markdown_to_docx(md_content, output_file)
    print("转换完成！")

if __name__ == '__main__':
    main()
