"""Presentation-only sample values. Never use these for real analytics."""

OVERVIEW = {
    "kpis": [
        {"label": "Total revenue", "value": "Rp 1,28B", "change": "+12.8%", "icon": "↗", "tone": "indigo"},
        {"label": "Total orders", "value": "8,492", "change": "+8.2%", "icon": "▣", "tone": "violet"},
        {"label": "Average order value", "value": "Rp 151.278", "change": "+4.3%", "icon": "◈", "tone": "sky"},
        {"label": "Canceled orders", "value": "312", "change": "3.7% of orders", "icon": "✕", "tone": "rose"},
    ],
    "monthly_sales": {"labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], "values": [68, 74, 71, 83, 91, 87, 99, 105, 101, 116, 111, 128]},
    "payments": {"labels": ["E-wallet", "Bank transfer", "COD", "Card"], "values": [42, 31, 19, 8]},
    "statuses": {"labels": ["Completed", "Processing", "Shipped", "Canceled"], "values": [67, 15, 14, 4]},
    "recent": [
        {"id": "ID-2025-08491", "customer": "Jakarta", "date": "12 Nov 2025", "amount": "Rp 428.000", "status": "Completed"},
        {"id": "ID-2025-08490", "customer": "Bandung", "date": "12 Nov 2025", "amount": "Rp 215.500", "status": "Shipped"},
        {"id": "ID-2025-08489", "customer": "Surabaya", "date": "11 Nov 2025", "amount": "Rp 687.000", "status": "Processing"},
        {"id": "ID-2025-08488", "customer": "Medan", "date": "11 Nov 2025", "amount": "Rp 129.000", "status": "Canceled"},
    ],
}
