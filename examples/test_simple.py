import flet as ft


@ft.component
def App() -> ft.Control:

    return ft.Column([ft.Text("Hello World", size=30)])


if __name__ == "__main__":
    ft.run(lambda page: page.render(App))
