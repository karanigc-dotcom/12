"""Shared Excel workbook helpers for admin export endpoints."""
import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from fastapi.responses import StreamingResponse


# Standard styling constants
HEADER_FILL = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
HEADER_FONT = Font(color='FFFFFF', bold=True)
NOTE_FILL = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
GREEN_FILL = PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid')

STATUS_STYLES = {
    'approved': (PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid'), Font(color='10B981', bold=True)),
    'rejected': (PatternFill(start_color='FEF2F2', end_color='FEF2F2', fill_type='solid'), Font(color='EF4444', bold=True)),
    'pending': (PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid'), Font(color='F59E0B', bold=True)),
}


def create_styled_workbook(sheet_title: str, headers: list) -> tuple:
    """Create a workbook with styled header row. Returns (workbook, worksheet)."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center')
    return wb, ws


def apply_status_style(cell, status: str) -> None:
    """Apply color styling to a status cell based on its value."""
    fill, font = STATUS_STYLES.get(status, STATUS_STYLES['pending'])
    cell.fill = fill
    cell.font = font


def set_column_widths(ws, widths: dict) -> None:
    """Set column widths. widths is a dict of column_letter -> width."""
    for col_letter, width in widths.items():
        ws.column_dimensions[col_letter].width = width


def auto_column_widths(ws, min_width: int = 12, max_width: int = 40) -> None:
    """Auto-size columns based on content length."""
    for column in ws.columns:
        col_letter = column[0].column_letter
        max_length = 0
        for cell in column:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max(max_length + 2, min_width), max_width)


def workbook_to_response(wb: Workbook, filename: str) -> StreamingResponse:
    """Convert a workbook to a FastAPI StreamingResponse."""
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )
