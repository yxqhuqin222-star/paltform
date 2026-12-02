import json
import os
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from PIL import Image, ImageDraw, ImageFont


GRADES = ('初一', '初二', '初三')
FIELDS = ('线索渠道二级分类', '年级', '流量期次', '价体', '例子量')
EXCLUDED_GROUPS = {
    ('常规外呼', '1'),
    ('常规外呼', '18.8'),
    ('常规外呼', '57.6'),
    ('外部微转-社群', '1'),
    ('外部微转-社群', '18.8'),
    ('大模型外呼', '9.9'),
    ('LEC内测', '18.8'),
}
SCALE = 2
TABLE_COLUMNS = (0, 68, 161, 254, 347, 419, 531)
INK, MUTED, BLUE = '#17273A', '#536579', '#24486D'
GREEN, RED, LINE = '#14654E', '#A13A38', '#DCE4ED'
WORKBOOK_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MAX_UPLOAD = 10 * 1024 * 1024
HISTORY_PATH = Path.home() / 'Library' / 'Application Support' / 'paltform' / 'junior-weekly-report' / 'history.json'


def read_periods(workbook_bytes):
    data = defaultdict(dict)
    with BytesIO(workbook_bytes) as file:
        workbook = load_workbook(file, read_only=True, data_only=True)
        try:
            sources = []
            for sheet in workbook:
                rows = iter(sheet.values)
                headers = next(rows, ())
                if set(FIELDS).issubset(headers):
                    sources.append((sheet.title, rows, [headers.index(name) for name in FIELDS]))
            if len(sources) != 1:
                raise ValueError('需要一个包含渠道、年级、期次、价体和例子量字段的明细表。')
            name, rows, indices = sources[0]
            for row_number, row in enumerate(rows, start=2):
                values = [row[i] for i in indices]
                if all(value is None for value in values):
                    continue
                channel, grade, period, raw_price, count = values
                try:
                    price = Decimal(str(raw_price))
                    if not price.is_finite():
                        raise InvalidOperation
                    price = format(price.normalize(), 'f')
                except InvalidOperation as error:
                    raise ValueError(f'{name} 第 {row_number} 行的价体无效。') from error
                if not (isinstance(channel, str) and channel.strip() and grade in GRADES
                        and isinstance(period, str) and period.strip()
                        and type(count) is int and count >= 0):
                    raise ValueError(f'{name} 第 {row_number} 行的渠道、期次、年级或例子量无效。')
                counts = data[period.strip()]
                key = (channel.strip(), price, grade)
                counts[key] = counts.get(key, 0) + count
        finally:
            workbook.close()
    if not data:
        raise ValueError('没有可用的期次记录。')
    return data


def add_periods(history, incoming):
    if not history:
        labels = sorted(incoming, key=lambda label: re.sub(r'\d+', lambda m: m[0].zfill(10), label))
        return {label: [[*key, count] for key, count in incoming[label].items()] for label in labels}
    for period, counts in incoming.items():
        if period not in history:
            continue
        existing = {tuple(record[:3]): record[3] for record in history[period]}
        if existing != counts:
            raise ValueError(f'{period} 已有不同的历史数据，请先核对期次标签。')
    newest = [(period, counts) for period, counts in incoming.items() if period not in history]
    if not newest:
        return history
    if len(incoming) != 1:
        raise ValueError('历史已建立，每次请提供一个最新流量期次。')
    period, counts = newest[0]
    return {**history, period: [[*key, count] for key, count in counts.items()]}


def report_groups(history):
    groups = {}
    for period, records in history.items():
        for channel, price, grade, count in records:
            if (channel, price) in EXCLUDED_GROUPS:
                continue
            grades = groups.setdefault(channel, {}).setdefault(price, {}).setdefault(period, {})
            grades[grade] = count
    return groups


def show_count(count):
    return '—' if count is None else f'{count:,}'


def show_rate(value, base, signed=False):
    if value is None or not base:
        return '—'
    rate = (Decimal(value) * 100 / base).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    return f'{rate:+.1f}%' if signed and rate else f'{abs(rate):.1f}%'


def render(history):
    groups = report_groups(history)
    periods = list(history)
    margin, table_gap, channel_gap = 24, 18, 16
    channel_space, price_space, header_height, row_height = 31, 26, 36, 31
    table_width = TABLE_COLUMNS[-1]
    channel_height = channel_space + price_space + header_height + (len(periods) + 1) * row_height
    columns = max(map(len, groups.values()), default=1)
    blocks = sorted(groups.items(), key=lambda item: -len(item[1]))
    rows = []
    current, used = [], 0
    for block in blocks:
        span = len(block[1])
        if used and used + span > columns:
            rows.append(current)
            current, used = [], 0
        current.append(block)
        used += span
    if current:
        rows.append(current)
    width = 2 * margin + columns * table_width + (columns - 1) * table_gap
    height = 2 * margin + len(rows) * channel_height + max(0, len(rows) - 1) * channel_gap
    image = Image.new('RGB', (width * SCALE, height * SCALE), '#F6F8FB')
    draw = ImageDraw.Draw(image)
    installed_font = Path('/System/Library/Fonts/PingFang.ttc')
    system_assets = Path('/System/Library/AssetsV2')
    candidates = [installed_font, *sorted(system_assets.glob('com_apple_MobileAsset_Font*/**/PingFang.ttc'))]
    fonts = {}
    for candidate in candidates:
        if not candidate.is_file():
            continue
        for index in range(100):
            try:
                face = ImageFont.truetype(str(candidate), 24, index=index)
            except OSError:
                break
            name, weight = face.getname()
            if name == 'PingFang SC' and weight in ('Regular', 'Semibold'):
                fonts[weight] = (candidate, index)
        if len(fonts) == 2:
            break
    if len(fonts) != 2:
        raise ValueError('本机缺少苹方简体常规或半粗体。')

    @lru_cache
    def font(size, bold):
        path, index = fonts['Semibold' if bold else 'Regular']
        return ImageFont.truetype(str(path), size * SCALE, index=index)

    def pixels(*coords):
        return tuple(round(coord * SCALE) for coord in coords)

    def rect(x0, y0, x1, y1, color, radius=0):
        bounds = pixels(x0, y0, x1, y1)
        if radius:
            draw.rounded_rectangle(bounds, radius=radius * SCALE, fill=color)
        else:
            draw.rectangle(bounds, fill=color)

    def rule(x0, y0, x1, y1, color=LINE):
        draw.line(pixels(x0, y0, x1, y1), fill=color, width=SCALE)

    def label(x, y, value, size, color=INK, bold=False, align='m', max_width=None):
        face = font(size, bold)
        if max_width is not None:
            text_width = face.getlength(value) / SCALE
            if text_width > max_width:
                face = font(max(1, int(size * max_width / text_width)), bold)
        position, anchor = pixels(x, y), align + 'm'
        bounds = draw.textbbox(position, value, font=face, anchor=anchor)
        if not (0 <= bounds[0] <= bounds[2] <= image.width
                and 0 <= bounds[1] <= bounds[3] <= image.height):
            raise ValueError(f'图片文字超出边界：{value}')
        draw.text(position, value, font=face, fill=color, anchor=anchor)

    def draw_price(left, y, price, by_period):
        right = left + table_width
        boundaries = [left + offset for offset in TABLE_COLUMNS]
        centers = [(a + b) / 2 for a, b in zip(boundaries, boundaries[1:])]
        cell_widths = [b - a - 10 for a, b in zip(boundaries, boundaries[1:])]
        price_label = f'价体 {price}'
        badge_width = min(table_width, font(15, True).getlength(price_label) / SCALE + 20)
        rect(left, y, left + badge_width, y + 22, '#E4EDF6', radius=5)
        label(left + badge_width / 2, y + 11, price_label, 15, BLUE, True, max_width=badge_width - 20)
        y += price_space
        top = y
        rect(left, y, right, y + header_height, '#DFEAF6')
        label(centers[0], y + 18, '流量期次', 14, BLUE, True)
        for i, grade in enumerate(GRADES, start=1):
            label(centers[i], y + 11, grade, 15, BLUE, True)
            label(centers[i], y + 26, '例子量 / 占比', 11, MUTED)
        label(centers[4], y + 18, '例子量合计', 13, BLUE, True)
        label(centers[5], y + 11, '较上期', 15, BLUE, True)
        label(centers[5], y + 26, '增减量 / 涨跌幅', 11, MUTED)
        y += header_height

        summed = defaultdict(int)
        for counts in by_period.values():
            for grade, count in counts.items():
                summed[grade] += count
        previous = None
        for index, period in enumerate([*periods, '总计']):
            is_total = index == len(periods)
            is_latest = index == len(periods) - 1
            counts = summed if is_total else by_period.get(period)
            total = sum(counts.values()) if counts is not None else None
            middle = y + row_height / 2
            background = '#E7EFF8' if is_total else '#F1F6FC' if is_latest else '#FFFFFF'
            rect(left, y, right, y + row_height, background)
            rule(left, y, right, y, '#B8CADF' if is_total else LINE)
            if is_latest:
                rect(left, y + 1, left + 3, y + row_height - 1, '#386991')
            emphasis = is_total or is_latest
            label(centers[0], middle, period, 16, BLUE if emphasis else INK, emphasis,
                  max_width=cell_widths[0])
            for i, grade in enumerate(GRADES, start=1):
                count = counts.get(grade) if counts is not None else None
                if count is None:
                    label(centers[i], middle, '—', 15, MUTED)
                    continue
                rate = show_rate(count, total)
                label(boundaries[i] + 42, middle, show_count(count), 16, bold=emphasis,
                      align='r', max_width=37)
                label(boundaries[i + 1] - 6, middle, rate, 13,
                      MUTED if rate == '—' else GREEN, is_total, align='r', max_width=40)
            label(centers[4], middle, show_count(total), 18, MUTED if total is None else INK, True,
                  max_width=cell_widths[4])
            if previous is None or total is None or is_total:
                label(centers[5], middle, '—', 15, MUTED)
            else:
                change = total - previous
                color = GREEN if change > 0 else RED if change < 0 else MUTED
                label(boundaries[5] + 47, middle, f'{change:+,}' if change else '0', 16, color, True,
                      align='r', max_width=42)
                label(right - 8, middle, show_rate(change, previous, signed=True), 13, color,
                      align='r', max_width=52)
            previous = total
            y += row_height
        for x in boundaries:
            rule(x, top, x, y)
        rule(left, top, right, top)
        rule(left, y, right, y)

    for row_index, row in enumerate(rows):
        top = margin + row_index * (channel_height + channel_gap)
        column = 0
        for channel, prices in row:
            span = len(prices)
            left = margin + column * (table_width + table_gap)
            block_width = span * table_width + (span - 1) * table_gap
            label(left, top + 12, channel, 25, bold=True, align='l', max_width=block_width)
            for offset, (price, by_period) in enumerate(sorted(prices.items(), key=lambda item: Decimal(item[0]))):
                draw_price(left + offset * (table_width + table_gap), top + channel_space, price, by_period)
            column += span
    return image


class JuniorWeeklyReport:
    workbook_type = WORKBOOK_TYPE
    max_upload = MAX_UPLOAD

    def __init__(self, history_path=HISTORY_PATH):
        self.history_path = history_path
        self.lock = Lock()

    def read_history(self):
        try:
            return json.loads(self.history_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {}
        except (ValueError, UnicodeError) as error:
            raise OSError('无法读取初中周报历史底稿。') from error

    def write_history(self, history):
        folder = self.history_path.parent
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder, delete=False) as snapshot:
            snapshot_path = Path(snapshot.name)
            try:
                json.dump(history, snapshot, ensure_ascii=False, indent=2)
                snapshot.flush()
                os.replace(snapshot_path, self.history_path)
            finally:
                snapshot_path.unlink(missing_ok=True)

    @staticmethod
    def summary(history):
        return {
            'periods': list(history),
            'groups': sum(map(len, report_groups(history).values())),
        }

    def status(self):
        return self.summary(self.read_history())

    def update(self, workbook):
        try:
            incoming = read_periods(workbook)
        except (BadZipFile, InvalidFileException, KeyError, ParseError, OSError) as error:
            raise ValueError('无法读取 Excel，请检查文件后重试。') from error
        with self.lock:
            existing = self.read_history()
            history = add_periods(existing, incoming)
            if history != existing:
                if not report_groups(history):
                    raise ValueError('当前底稿没有可展示的渠道价体。')
                render(history)
                self.write_history(history)
            return self.summary(history)

    def image(self):
        history = self.read_history()
        if not history:
            raise ValueError('请先上传初中周报底表。')
        output = BytesIO()
        render(history).save(output, format='PNG', optimize=True)
        return output.getvalue(), next(reversed(history))
