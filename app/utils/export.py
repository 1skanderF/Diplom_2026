import io, csv
from typing import List
from app import models


def predictions_to_csv(predictions: List) -> bytes:
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["ID","Клиент","Дата","Страна","Пол","Возраст","Кредит.рейтинг",
                "Баланс","Зарплата","Продуктов","Карта","Активный","Вероятность %",
                "Уровень риска","Решение","Аналитик"])
    for p in predictions:
        w.writerow([p.id, p.customer.full_name if p.customer else "—",
            p.created_at.strftime("%d.%m.%Y %H:%M") if p.created_at else "",
            p.geography, p.gender, p.age, p.credit_score,
            round(p.balance, 2), round(p.estimated_salary, 2), p.num_of_products,
            "Да" if p.has_cr_card else "Нет", "Да" if p.is_active_member else "Нет",
            round(p.probability * 100, 1), p.risk_level,
            "Уйдёт" if p.churn else "Останется",
            p.user.full_name if p.user else "—"])
    return output.getvalue().encode("utf-8-sig")


def customers_to_csv(customers: List) -> bytes:
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["ID","ФИО","Email","Телефон","Счёт","Страна","Пол","Возраст",
                "Стаж","Баланс","Кредит.рейтинг","Продуктов","Карта",
                "Активный","Зарплата","Последний риск","Добавлен"])
    for c in customers:
        last = sorted(c.predictions, key=lambda x: x.created_at or 0, reverse=True)
        w.writerow([c.id, c.full_name, c.email or "", c.phone or "",
            c.account_number or "", c.geography, c.gender, c.age, c.tenure,
            round(c.balance,2), c.credit_score, c.num_of_products,
            "Да" if c.has_cr_card else "Нет", "Да" if c.is_active_member else "Нет",
            round(c.estimated_salary,2), last[0].risk_level if last else "—",
            c.created_at.strftime("%d.%m.%Y") if c.created_at else ""])
    return output.getvalue().encode("utf-8-sig")


def predictions_to_xlsx(predictions: List) -> bytes:
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return predictions_to_csv(predictions)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Предсказания оттока"

    hfill = PatternFill("solid", fgColor="1a1f35")
    hfont = Font(bold=True, color="FFFFFF", size=10)
    border = Border(**{s: Side(style='thin', color='CCCCCC')
                      for s in ('left','right','top','bottom')})

    headers = ["ID","Клиент","Дата","Страна","Пол","Возраст","Кред.рейтинг",
               "Баланс (€)","Зарплата (€)","Прод.","Карта","Актив.",
               "Вер-ть %","Риск","Решение","Аналитик"]
    widths  = [5,22,16,10,8,8,12,14,14,7,8,8,11,12,14,20]

    for col,(h,w) in enumerate(zip(headers,widths),1):
        cell = ws.cell(row=1,column=col,value=h)
        cell.font=hfont; cell.fill=hfill; cell.border=border
        cell.alignment=Alignment(horizontal="center",vertical="center")
        ws.column_dimensions[get_column_letter(col)].width=w
    ws.row_dimensions[1].height=22

    risk_colors = {"ВЫСОКИЙ":"FFE0E0","СРЕДНИЙ":"FFF3CD","НИЗКИЙ":"E0F7EC"}
    for ri,p in enumerate(predictions,2):
        rfill = PatternFill("solid", fgColor=risk_colors.get(p.risk_level,"FFFFFF"))
        vals = [p.id, p.customer.full_name if p.customer else "—",
                p.created_at.strftime("%d.%m.%Y %H:%M") if p.created_at else "",
                p.geography,p.gender,p.age,p.credit_score,
                round(p.balance,2),round(p.estimated_salary,2),p.num_of_products,
                "Да" if p.has_cr_card else "Нет","Да" if p.is_active_member else "Нет",
                round(p.probability*100,1),p.risk_level,
                "Уйдёт" if p.churn else "Останется",
                p.user.full_name if p.user else "—"]
        for ci,v in enumerate(vals,1):
            cell=ws.cell(row=ri,column=ci,value=v)
            cell.border=border; cell.alignment=Alignment(horizontal="center")
            if ci in (13,14,15): cell.fill=rfill

    # Summary sheet
    ws2=wb.create_sheet("Сводка")
    total=len(predictions); churned=sum(1 for p in predictions if p.churn)
    high=sum(1 for p in predictions if p.risk_level=="ВЫСОКИЙ")
    mid=sum(1 for p in predictions if p.risk_level=="СРЕДНИЙ")
    low=sum(1 for p in predictions if p.risk_level=="НИЗКИЙ")
    avg_p=round(sum(p.probability for p in predictions)/total*100,1) if total else 0
    ws2.column_dimensions["A"].width=28; ws2.column_dimensions["B"].width=14
    for ri,(label,val) in enumerate([
        ("Всего предсказаний",total),("Прогноз ухода",churned),
        ("Прогноз удержания",total-churned),("Средняя вероятность %",avg_p),
        ("Высокий риск",high),("Средний риск",mid),("Низкий риск",low)],1):
        ws2.cell(row=ri,column=1,value=label).font=Font(bold=True)
        ws2.cell(row=ri,column=2,value=val)

    buf=io.BytesIO(); wb.save(buf); return buf.getvalue()
