"""
Irish Grown – Producer Mobile App
Built with Flet (https://flet.dev)

Run locally:   python main.py
Build APK:     flet build apk --project "Irish Grown Producer"
"""

import flet as ft

from api import ApiClient

# ── Colour palette (mirrors the web app) ──────────────────────────────────────
BG     = "#0e1a12"
CARD   = "#16241a"
ACCENT = "#1bc467"
BORDER = "#2a3d2e"
MUTED  = "#7a9a82"
ERR    = "#ff8a80"


def main(page: ft.Page):
    page.title      = "Irish Grown Producer"
    page.bgcolor    = BG
    page.padding    = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.theme      = ft.Theme(color_scheme_seed=ACCENT, use_material3=True)

    api   = ApiClient()
    _data = {"products": [], "orders": [], "transactions": []}

    # ── Shared widget helpers ─────────────────────────────────────────────────

    def status_badge(status: str) -> ft.Container:
        s = (status or "").lower()
        if "complet" in s or "deliver" in s:
            bg, fg = "#1a3d1e", "#80e27e"
        elif "cancel" in s or "refund" in s:
            bg, fg = "#3d1a1a", ERR
        else:
            bg, fg = "#3d331a", "#ffd740"
        return ft.Container(
            content=ft.Text(status or "—", size=11, color=fg, weight=ft.FontWeight.BOLD),
            bgcolor=bg,
            border=ft.border.all(1, fg + "55"),
            border_radius=10,
            padding=ft.padding.symmetric(horizontal=10, vertical=3),
        )

    def stock_colour(n: int) -> str:
        if n <= 0:  return ERR
        if n <= 5:  return "#ffd740"
        return "#80e27e"

    def empty_state(msg: str) -> ft.Container:
        return ft.Container(
            content=ft.Text(msg, color=MUTED, size=14, text_align=ft.TextAlign.CENTER),
            alignment=ft.Alignment.CENTER,
            padding=48,
        )

    # ── Stat cards ────────────────────────────────────────────────────────────

    stat_products = ft.Text("—", size=20, weight=ft.FontWeight.W_800, color="white")
    stat_orders   = ft.Text("—", size=20, weight=ft.FontWeight.W_800, color="white")
    stat_revenue  = ft.Text("—", size=20, weight=ft.FontWeight.W_800, color="white")

    def _stat_card(text_ctrl, label: str, icon) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Icon(icon, color=ACCENT, size=22),
                    text_ctrl,
                    ft.Text(label, size=9, color=MUTED, weight=ft.FontWeight.BOLD,
                            style=ft.TextStyle(letter_spacing=0.8)),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                tight=True,
            ),
            bgcolor=CARD,
            border=ft.border.all(1, BORDER),
            border_radius=14,
            padding=12,
            expand=True,
        )

    stats_row = ft.Container(
        content=ft.Row(
            [
                _stat_card(stat_products, "PRODUCTS",    ft.Icons.CATEGORY_OUTLINED),
                _stat_card(stat_orders,   "ORDERS",      ft.Icons.SHOPPING_CART_OUTLINED),
                _stat_card(stat_revenue,  "REVENUE",     ft.Icons.ATTACH_MONEY),
            ],
            spacing=8,
        ),
        padding=ft.padding.symmetric(horizontal=16, vertical=10),
    )

    # ── Stock-update dialog ───────────────────────────────────────────────────

    _editing_id = [None]

    stock_field = ft.TextField(
        label="Stock level",
        keyboard_type=ft.KeyboardType.NUMBER,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color="white",
        label_style=ft.TextStyle(color=MUTED),
        bgcolor=BG,
        border_radius=10,
    )

    def _close_dlg(e=None):
        stock_dlg.open = False
        page.update()

    def _save_stock(e):
        try:
            new_stock = max(0, int(stock_field.value or "0"))
        except ValueError:
            return
        result = api.update_stock(_editing_id[0], new_stock)
        _close_dlg()
        if result.get("status") == "success":
            refresh()

    stock_dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Update stock", color="white", size=15, weight=ft.FontWeight.BOLD),
        content=ft.Container(
            content=ft.Column([stock_field], tight=True),
            bgcolor=CARD,
            padding=ft.padding.only(top=8),
            border_radius=12,
            width=280,
        ),
        bgcolor=CARD,
        shape=ft.RoundedRectangleBorder(radius=16),
        actions=[
            ft.TextButton("Cancel", on_click=_close_dlg,
                          style=ft.ButtonStyle(color=MUTED)),
            ft.ElevatedButton("Save", on_click=_save_stock,
                              bgcolor=ACCENT, color=BG),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def _open_stock_dlg(product_id: str, current_stock: int):
        _editing_id[0]   = product_id
        stock_field.value = str(current_stock)
        page.dialog       = stock_dlg
        stock_dlg.open    = True
        page.update()

    # ── Products tab ─────────────────────────────────────────────────────────

    products_list = ft.ListView(
        expand=True, spacing=8,
        padding=ft.padding.symmetric(horizontal=16, vertical=8),
    )

    def build_products():
        products_list.controls.clear()
        if not _data["products"]:
            products_list.controls.append(empty_state("No products yet"))
            return
        for p in _data["products"]:
            stock = int(p.get("stock") or 0)
            pid   = p.get("id", "")

            def make_handler(p_id, p_stock):
                return lambda e: _open_stock_dlg(p_id, p_stock)

            products_list.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(p.get("name", ""), size=14,
                                            weight=ft.FontWeight.W_600, color="white"),
                                    ft.Text(p.get("category") or "Uncategorised",
                                            size=11, color=MUTED),
                                ],
                                expand=True, spacing=2,
                            ),
                            ft.Text(str(stock), size=20, weight=ft.FontWeight.W_800,
                                    color=stock_colour(stock)),
                            ft.IconButton(
                                ft.Icons.EDIT_OUTLINED,
                                icon_color=ACCENT,
                                icon_size=20,
                                tooltip="Update stock",
                                on_click=make_handler(pid, stock),
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=CARD,
                    border=ft.border.all(1, BORDER),
                    border_radius=12,
                    padding=ft.padding.symmetric(horizontal=16, vertical=12),
                )
            )

    # ── Orders tab ───────────────────────────────────────────────────────────

    orders_list = ft.ListView(
        expand=True, spacing=8,
        padding=ft.padding.symmetric(horizontal=16, vertical=8),
    )

    def build_orders():
        orders_list.controls.clear()
        if not _data["orders"]:
            orders_list.controls.append(empty_state("No orders yet"))
            return
        for o in _data["orders"]:
            date_str = str(o.get("date", ""))[:10]
            total    = float(o.get("total") or 0)
            orders_list.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        f"#{str(o.get('id', ''))[:8]}…",
                                        size=11, color=MUTED, expand=True,
                                    ),
                                    status_badge(o.get("status", "")),
                                ],
                            ),
                            ft.Row(
                                [
                                    ft.Text(o.get("customer", "—"), size=14,
                                            color="white", expand=True),
                                    ft.Text(f"€{total:.2f}", size=14,
                                            weight=ft.FontWeight.W_700, color=ACCENT),
                                ],
                            ),
                            ft.Text(date_str, size=11, color=MUTED),
                        ],
                        spacing=6, tight=True,
                    ),
                    bgcolor=CARD,
                    border=ft.border.all(1, BORDER),
                    border_radius=12,
                    padding=ft.padding.symmetric(horizontal=16, vertical=12),
                )
            )

    # ── Transactions tab ──────────────────────────────────────────────────────

    transactions_list = ft.ListView(
        expand=True, spacing=8,
        padding=ft.padding.symmetric(horizontal=16, vertical=8),
    )

    def build_transactions():
        transactions_list.controls.clear()
        if not _data["transactions"]:
            transactions_list.controls.append(empty_state("No transactions yet"))
            return
        for t in _data["transactions"]:
            date_str = str(t.get("date", ""))[:10]
            transactions_list.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(t.get("type", "Sale"), size=13,
                                            color="white"),
                                    ft.Text(date_str, size=11, color=MUTED),
                                ],
                                expand=True, spacing=2,
                            ),
                            ft.Column(
                                [
                                    ft.Text(str(t.get("amount", "—")), size=14,
                                            weight=ft.FontWeight.W_700, color=ACCENT,
                                            text_align=ft.TextAlign.RIGHT),
                                    status_badge(t.get("status", "")),
                                ],
                                horizontal_alignment=ft.CrossAxisAlignment.END,
                                spacing=4, tight=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=CARD,
                    border=ft.border.all(1, BORDER),
                    border_radius=12,
                    padding=ft.padding.symmetric(horizontal=16, vertical=12),
                )
            )

    # ── Data loading ──────────────────────────────────────────────────────────

    loading_ring = ft.ProgressRing(color=ACCENT, width=18, height=18,
                                   stroke_width=2, visible=False)

    def refresh(e=None):
        loading_ring.visible = True
        page.update()

        _data["products"]     = api.products()
        _data["orders"]       = api.orders()
        _data["transactions"] = api.transactions()

        stat_products.value = str(len(_data["products"]))
        stat_orders.value   = str(len(_data["orders"]))

        revenue = sum(
            float(str(t.get("amount", "0")).replace("€", "").replace(",", "") or 0)
            for t in _data["transactions"]
            if "complet" in (t.get("status") or "").lower()
        )
        stat_revenue.value = f"€{revenue:.0f}"

        build_products()
        build_orders()
        build_transactions()

        loading_ring.visible = False
        page.update()

    # ── Tab switching ─────────────────────────────────────────────────────────

    tab_body = ft.Container(expand=True)
    _tabs    = [products_list, orders_list, transactions_list]

    def switch_tab(index: int):
        tab_body.content = _tabs[index]
        page.update()

    nav_bar = ft.NavigationBar(
        selected_index=0,
        bgcolor=CARD,
        indicator_color=ACCENT + "33",
        on_change=lambda e: switch_tab(e.control.selected_index),
        destinations=[
            ft.NavigationBarDestination(
                icon=ft.Icons.CATEGORY_OUTLINED,
                selected_icon=ft.Icons.CATEGORY,
                label="Products",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.SHOPPING_CART_OUTLINED,
                selected_icon=ft.Icons.SHOPPING_CART,
                label="Orders",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.RECEIPT_OUTLINED,
                selected_icon=ft.Icons.RECEIPT_LONG,
                label="Transactions",
            ),
        ],
    )

    tab_body.content = products_list  # default tab

    # ── Dashboard view ────────────────────────────────────────────────────────

    def do_logout(e):
        api.logout()
        page.go("/")

    dashboard_view = ft.View(
        route="/dashboard",
        appbar=ft.AppBar(
            title=ft.Text("Producer Portal", color="white",
                          weight=ft.FontWeight.BOLD, size=16),
            bgcolor=CARD,
            center_title=False,
            actions=[
                ft.Container(content=loading_ring,
                             padding=ft.padding.only(right=4),
                             alignment=ft.Alignment.CENTER),
                ft.IconButton(ft.Icons.REFRESH_OUTLINED, icon_color=ACCENT,
                              tooltip="Refresh", on_click=refresh),
                ft.IconButton(ft.Icons.LOGOUT, icon_color=MUTED,
                              tooltip="Sign out", on_click=do_logout),
            ],
        ),
        controls=[
            stats_row,
            tab_body,
        ],
        navigation_bar=nav_bar,
        bgcolor=BG,
        padding=0,
    )

    # ── Login view ────────────────────────────────────────────────────────────

    username_field = ft.TextField(
        label="Username",
        border_color=BORDER,
        focused_border_color=ACCENT,
        color="white",
        label_style=ft.TextStyle(color=MUTED),
        prefix_icon=ft.Icons.PERSON_OUTLINE,
        bgcolor=CARD,
        border_radius=10,
    )
    password_field = ft.TextField(
        label="Password",
        password=True,
        can_reveal_password=True,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color="white",
        label_style=ft.TextStyle(color=MUTED),
        prefix_icon=ft.Icons.LOCK_OUTLINE,
        bgcolor=CARD,
        border_radius=10,
    )
    login_error = ft.Text("", color=ERR, size=13, text_align=ft.TextAlign.CENTER)

    def do_login(e):
        login_error.value = ""
        if not username_field.value or not password_field.value:
            login_error.value = "Please enter your username and password."
            page.update()
            return
        result = api.login(username_field.value.strip(), password_field.value)
        if result.get("status") == "success":
            page.go("/dashboard")
            refresh()
        else:
            login_error.value = result.get("message", "Login failed. Please try again.")
            page.update()

    password_field.on_submit = do_login

    login_view = ft.View(
        route="/",
        controls=[
            ft.Container(
                expand=True,
                padding=ft.padding.symmetric(horizontal=28),
                content=ft.Column(
                    [
                        ft.Container(height=60),
                        # Logo
                        ft.Row(
                            [
                                ft.Container(
                                    content=ft.Icon(ft.Icons.GRASS,
                                                    color=ACCENT, size=36),
                                    bgcolor=ACCENT + "22",
                                    border_radius=18,
                                    padding=14,
                                )
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        ft.Container(height=20),
                        ft.Text("Irish Grown", size=30, weight=ft.FontWeight.W_800,
                                color="white", text_align=ft.TextAlign.CENTER),
                        ft.Text("Producer Portal", size=14, color=MUTED,
                                text_align=ft.TextAlign.CENTER),
                        ft.Container(height=36),
                        username_field,
                        ft.Container(height=10),
                        password_field,
                        ft.Container(height=6),
                        login_error,
                        ft.Container(height=18),
                        ft.Row(
                            [
                                ft.ElevatedButton(
                                    content=ft.Row(
                                        [
                                            ft.Icon(ft.Icons.LOGIN, size=18),
                                            ft.Text("Sign In",
                                                    weight=ft.FontWeight.BOLD),
                                        ],
                                        alignment=ft.MainAxisAlignment.CENTER,
                                        spacing=8,
                                        tight=True,
                                    ),
                                    on_click=do_login,
                                    bgcolor=ACCENT,
                                    color=BG,
                                    style=ft.ButtonStyle(
                                        shape=ft.RoundedRectangleBorder(radius=10),
                                    ),
                                    height=50,
                                    expand=True,
                                )
                            ],
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    spacing=0,
                ),
            )
        ],
        bgcolor=BG,
    )

    # ── Routing ───────────────────────────────────────────────────────────────

    def route_change(e):
        page.views.clear()
        if page.route == "/dashboard":
            page.views.append(dashboard_view)
        else:
            page.views.append(login_view)
        page.update()

    def view_pop(e):
        page.views.pop()
        if page.views:
            page.go(page.views[-1].route)

    page.on_route_change = route_change
    page.on_view_pop     = view_pop

    # Check for a live session from a previous run
    session = api.me()
    if session.get("logged_in") and session.get("user_type") == "producer":
        page.go("/dashboard")
        refresh()
    else:
        page.go("/")


ft.app(target=main)
