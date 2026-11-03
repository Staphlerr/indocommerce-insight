"""Presentation-only sample values for analytics pages."""

SALES = {
    "kpis": [
        {"label": "Gross sales", "value": "Rp 1.42B", "change": "+14.2%", "icon": "↗", "tone": "indigo"},
        {"label": "Units sold", "value": "12,684", "change": "+9.6%", "icon": "▣", "tone": "violet"},
        {"label": "Top category", "value": "Electronics", "change": "28% of sales", "icon": "◈", "tone": "sky"},
    ],
    "trend": {"labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], "values": [73, 81, 76, 90, 98, 96, 108, 112, 109, 121, 118, 138]},
    "categories": {"labels": ["Electronics", "Fashion", "Home & Living", "Beauty", "Other"], "values": [28, 24, 21, 16, 11]},
    "regions": [
        {"name": "DKI Jakarta", "share": 32, "value": "Rp 412M"},
        {"name": "Jawa Barat", "share": 26, "value": "Rp 334M"},
        {"name": "Jawa Timur", "share": 19, "value": "Rp 244M"},
        {"name": "Jawa Tengah", "share": 13, "value": "Rp 167M"},
        {"name": "Other provinces", "share": 10, "value": "Rp 128M"},
    ],
}

SHIPPING = {
    "kpis": [
        {"label": "Shipping cost", "value": "Rp 96.4M", "change": "Total paid", "icon": "↗", "tone": "indigo"},
        {"label": "Average per order", "value": "Rp 11.350", "change": "Across all orders", "icon": "▣", "tone": "violet"},
        {"label": "Shipping discounts", "value": "Rp 24.8M", "change": "25.7% of cost", "icon": "◈", "tone": "sky"},
        {"label": "Cancellation rate", "value": "3.7%", "change": "312 orders", "icon": "✕", "tone": "rose"},
    ],
    "methods": {"labels": ["Regular", "Express", "Same day", "Economy"], "values": [47, 28, 15, 10]},
    "discounts": {"labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], "values": [1.2, 1.4, 1.5, 1.6, 1.7, 1.9, 2.0, 2.1, 2.2, 2.3, 2.4, 2.5]},
    "cancellations": [
        {"reason": "Changed mind", "share": 38},
        {"reason": "Payment issue", "share": 27},
        {"reason": "Delivery time", "share": 21},
        {"reason": "Other", "share": 14},
    ],
}
