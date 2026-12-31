from ursina import *
from ursina.ursinastuff import DotDict

# class button_classButton):
#     def __init__(self, text='', **kwargs):
#         super().__init__(text=text, scale=(.25, .075), highlight_color=color.azure, **kwargs)
#         for k, v in kwargs.items():
#             setattr(self, k, v)


class MainMenu(Entity):
    def __init__(self, button_class=Button, button_size=Vec2(.25,.075), button_spacing=1.25, options_save_folder:Path=None, **kwargs):
        super().__init__(parent=camera.ui)
        self.button_size = button_size
        for key, value in kwargs.items():
            setattr(self, key, value)

        absoulte_button_spacing = button_size[1] * button_spacing

        self.menu_parent = Entity(parent=self, y=0)
        self.main_menu = Entity(parent=self.menu_parent, y=.15)
        self.load_menu = Entity(parent=self.menu_parent)
        # self.options_menu = Entity(parent=self.menu_parent)
        from ursina.prefabs.options_menu import OptionsMenu
        self.options_menu = OptionsMenu(parent=self, enabled=False, save_folder=options_save_folder)

        self.state_handler = Animator({
            'main_menu': self.main_menu,
            'load_menu': self.load_menu,
            'options_menu': self.options_menu
        })

        # self.options_menu.on_close = Func(setattr, self.state_handler, 'state', 'main_menu')   # so we can get back from the options menu
        self.options_menu.back_button.on_click = Func(setattr, self.state_handler, 'state', 'main_menu')   # so we can get back from the options menu

        self.main_menu.buttons = DotDict(
            new = button_class(text='New Game', scale=button_size, on_click=Func(print_on_screen, 'Assign MainMenu().main_menu.buttons.new.on_click', origin=(0,0), position=(0,.1,-1))),
            load = button_class(text='Load', scale=button_size, on_click=Func(setattr, self.state_handler, 'state', 'load_menu')),
            options = button_class(text='Options', scale=button_size, on_click=Func(setattr, self.state_handler, 'state', 'options_menu')),
            quit = button_class(text='Quit', scale=button_size, on_click=application.quit),
        )

        for i, (name, button) in enumerate(self.main_menu.buttons.items()):
            button.parent = self.main_menu
            button.y = (-i - 2) * absoulte_button_spacing

        self.main_menu.buttons.load.buttons = []
        for i in range(3):
            b = button_class(parent=self.load_menu, scale=button_size, text=f'Slot {i}', y=-i * absoulte_button_spacing)
            self.main_menu.buttons.load.buttons.append(b)

        button_class(parent=self.load_menu, scale=button_size, text='Back', y=-5 * absoulte_button_spacing, on_click=Func(setattr, self.state_handler, 'state', 'main_menu'))


        target_alpha = self.main_menu.buttons.new.alpha
        for menu in (self.main_menu, self.load_menu, self.options_menu):
            def animate_in(menu=menu):
                for i, e in enumerate(menu.children):
                    e.original_x = e.x
                    e.x += .1
                    e.animate_x(e.original_x, delay=i * .05, duration=.1, curve=curve.out_quad, ignore_paused=True)
                    e.alpha = 0
                    e.animate('alpha', target_alpha, delay=i * .05, duration=.1, curve=curve.out_quad, ignore_paused=True)
                    if hasattr(e, 'text_entity'):
                        e.text_entity.alpha = 0
                        e.text_entity.animate('alpha', 1, delay=i * .05, duration=.1, ignore_paused=True)
            menu.on_enable = animate_in

        self.state_handler.state = 'main_menu'


if __name__ == '__main__':
    app = Ursina()
    MainMenu()
    app.run()
