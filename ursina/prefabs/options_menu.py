from ursina import Animator, Audio, Button, Entity, Slider, Text, audio, camera, color, hsv, scene, Vec2, window, Quad, Func, print_warning, input_handler, print_on_screen, mouse, Vec3
from ursina.prefabs.button_group import ButtonGroup
from ursina.prefabs.key_picker import KeyPicker
from pathlib import Path
from copy import deepcopy


class MenuButton(Button):
    def __init__(self, text='', **kwargs):
        super().__init__(text, scale=(.25, .075), highlight_color=color.azure, **kwargs)
        for key, value in kwargs.items():
            setattr(self, key ,value)

# button_size = (.25, .075)
button_spacing = .05

class OptionsMenu(Entity):
    already_loaded_settings = False # make sure settings only load once even if we have multiple instances, for example one from the main menu and on from the in-game menu.
    default_values = dict(parent=camera.ui)
    def __init__(self, z=-100, save_folder:Path=None, settings_file_name='override_settings.ursina_options', on_close:callable=Func(print,'on_close not assigned'), **kwargs):
        Entity.ignore_paused = True
        super().__init__(z=z, **(__class__.default_values | kwargs))
        self.save_folder = save_folder
        self.settings_file_name = settings_file_name
        self.on_close = on_close
        self.original_keybinds = deepcopy(input_handler.rebinds)
        self.text_scale = None
        self.language = None

        self.bg = Entity(parent=self, z=.01, scale=Vec2(1.1,.875), color=hsv(0,0,.1,1))
        self.bg.model = Quad(aspect=self.bg.scale.x/self.bg.scale.y, radius=.01)
        self.accessibility_menu = Entity(parent=self)

        self.text_scale_slider = Slider(0, 2, default=1, step=.1, dynamic=True, text='Text Size', parent=self.accessibility_menu, x=-.25)
        self.accessibility_menu.preview_text = Text(parent=self.text_scale_slider, position=Vec2(.55,0), text='Preview text', origin=(-.5,0))
        for t in [e for e in scene.entities if isinstance(e, Text)]:
            t.original_scale = t.scale
        def set_text_scale():
            for t in [e for e in scene.entities if isinstance(e, Text) and hasattr(e, 'original_scale')]:
                t.scale = t.original_scale * self.text_scale_slider.value
        self.text_scale_slider.on_value_changed = set_text_scale

        # from ursina.prefabs.checkbox import Checkbox
        # Text(parent=self.accessibility_menu, text='disable_screenshake', x=-.5)
        # disable_screenshake_checkbox = Checkbox(parent=self.accessibility_menu, label='disable_screenshake:', color=color.black, scale=.035)

        for i, e in enumerate(self.accessibility_menu.children):
            e.y = .3 + (-i * button_spacing)


        self.audio_settings_menu = Entity(parent=self)
        def update_volume_for_currently_playing():
            for e in scene.entities:
                if isinstance(e, Audio):
                    e.volume = e.volume

        volume_slider = Slider(0, 1, default=Audio.volume_multiplier, step=.01, text='Master Volume', parent=self.audio_settings_menu, x=-.25, dynamic=True)
        def set_volume(slider=volume_slider):
            Audio.volume_multiplier = slider.value
            update_volume_for_currently_playing()
        volume_slider.on_value_changed = set_volume

        for name, audio_group in audio.audio_groups.items():
            volume_slider = Slider(0, 1, default=audio_group.volume_multiplier, step=.01, text=f'{name.title()} Volume', parent=self.audio_settings_menu, x=-.25, dynamic=True)
            def set_volume(name=name, slider=volume_slider):
                audio.audio_groups[name].volume_multiplier = slider.value
                update_volume_for_currently_playing()
            volume_slider.on_value_changed = set_volume

        for i, e in enumerate(self.audio_settings_menu.children):
            e.y = .3 + (-i * button_spacing)

        self.graphics_menu = Entity(parent=self)
        window_mode_setting = ButtonGroup(('Borderless Fullscreen', 'Windowed'), x=-.5, y=.3, origin=(-.5,.5), parent=self.graphics_menu, label='Window Mode', deselected_color=color.hsv(0,0,0.05))
        def _set_window_mode():
            if window_mode_setting.value == window_mode_setting.options[0]:
                # window.borderless = True
                window.fullscreen = True
                # window.center_on_screen()
            elif window_mode_setting.value == window_mode_setting.options[1]:
                # window.borderless = False
                window.fullscreen = False
                # window.size = window.windowed_size
                # window.center_on_screen()
                # print('window.borderless:', window.borderless)
            # elif window_mode_setting.value == window_mode_setting.options[2]:
            #     window.fullscreen = False
            #     window.borderless = True
                # window.center_on_screen()
                # window.size = window.windowed_size
        window_mode_setting.on_value_changed = _set_window_mode

        window_index_setting = ButtonGroup([f'{i: ^10}' for i in range(len(window.monitors))], origin=(-.5,.5), parent=self.graphics_menu, position=(-.5,.5), label='Monitor', deselected_color=color.hsv(0,0,0.05))
        self.vsync_toggle = ButtonGroup(('On', 'Off'), origin=(-.5,.5), parent=self.graphics_menu, position=(-.5,.5), label='VSync', deselected_color=color.hsv(0,0,0.05), default='On' if window.vsync else 'Off')
        def _set_vsync():
            window.vsync = self.vsync_toggle.value == 'On'
        self.vsync_toggle.on_value_changed = _set_vsync

        from ursina.prefabs.dropdown_menu import DropdownMenu, DropdownMenuButton
        available_resolutions = [Vec2(*res) for res in (window.fullscreen_size, window.windowed_size, Vec2(1920,1080), Vec2(2560,1440), Vec2(2560,1600), Vec2(3840,2160), Vec2(3440,1440), Vec2(1920,1200), )
            if res[0] <= window.fullscreen_size[0] and res[1] <= window.fullscreen_size[1]]
        # print('available_resolutions', available_resolutions)
        buttons = [DropdownMenuButton(text=f'{res.X} × {res.Y}', color=hsv(0,0,.05), on_click=Func(setattr, window, 'size', res)) for res in available_resolutions]
        self.resolution_setting = DropdownMenu(parent=self.graphics_menu, position=(-.5,.1), text='Resolution', buttons=buttons, color=hsv(0,0,.05))

        for i, e in enumerate((window_mode_setting, window_index_setting, self.vsync_toggle, self.resolution_setting)):
            e.y = .3 + (-i * button_spacing*2)


        self.language_menu = ButtonGroup((
            'English',
            # 'Mandarin Chinese (官话)',
            # 'Spanish (español)',
            # 'Japanese (日本語 )',
            # 'German (Deutsch)',
            # 'Norwegian (bokmål)'
            ), y=.3, origin=(0,.5), parent=self, max_x=1, default=self.language)

        self.controls_menu = Entity(parent=self)
        rebinds = {}
        for input_key, emitted_keys in input_handler.rebinds.items():
            for e in emitted_keys:
                if e not in input_handler.Keys and len(e.split(' ',1)[0]) > 1 and not e.endswith(' up') and not e.endswith(' hold') and e != 'space':
                    if e not in rebinds:
                        rebinds[e] = [input_key, ]
                    else:
                        rebinds[e].append(input_key)
        longest_word = sorted([(len(w), w) for w in rebinds.keys()], reverse=True)[0][1] if rebinds else ''
        max_width = Text.get_width(longest_word+'    ', Text.default_monospace_font)

        self.rebind_fields = dict()
        for i, (key, value) in enumerate(rebinds.items()):
            text = Text(parent=self.controls_menu, font=Text.default_monospace_font, text=f'{key}:', text_origin=(-.5,0), scale=.75, origin=Vec2(-.5,0), position=Vec2(-.5,.35+(-i*.04)))
            fields_for_action = []
            for x in range(2):
                field_content = ' ' if x >= len(value) else value[x]
                field = Button(parent=self.controls_menu, text=f'{field_content}', scale=Vec2(.25,.035), origin=(-.5,0), text_origin=(-.5,0), text_size=.6, x=text.x+(max_width*text.scale.x)+(x*.275), y=text.y, color=color.hsv(0,0,.05,1), original=field_content)
                fields_for_action.append(field)
                field.text_entity.font = Text.default_monospace_font
                field.text_entity.x += .025
                def on_picked_key(new_key):
                    input_handler.unbind(self.key_picker.old_key)
                    input_handler.bind(self.key_picker.action, new_key)

                def open_key_picker(field=field, action=key):
                    self.key_picker.target_field = field
                    self.key_picker.enabled = True
                    self.key_picker.action = action     # action is the name used for the in-game action, like 'attack', 'back', etc.
                    self.key_picker.old_key = field.text
                    self.key_picker.on_submit = on_picked_key
                field.on_click = open_key_picker
            self.rebind_fields[key] = fields_for_action

        self.key_picker = KeyPicker(parent=self, enabled=False, z=-1)
        self.reset_keybinds_button = Button(parent=self.controls_menu, scale=(.1,.03), text_size=.75, position=(.5-.01,.4), text='Reset All', on_click=self.reset_keybinds, color=color.hsv(0,0,.05,1))
        self.load_options()

        self.save_button = Button(parent=self, scale=(.15,.05), color=color.azure, highlight_color=color.azure.tint(.1), position=(0,-.45), text='Save', on_click=self.save_options)
        self.back_button = Button(parent=self, scale=(.075,.05), color=color.hsv(0,0,.05,1), position=(-self.save_button.scale_x,-.45,), text='Back', on_click=self.on_close)

        self.state_handler = Animator({
            'controls' :        self.controls_menu,
            'graphics' :        self.graphics_menu,
            'audio' :           self.audio_settings_menu,
            'accessibility' :   self.accessibility_menu,
            'language' :        self.language_menu,
            }
        )

        # self.side_menu = ButtonList({key.title(): Func(setattr, self.state_handler, 'state', key) for key, value in self.state_handler.animations.items()},
        #     parent=self, position=window.left, origin=(-.5,0),)
        # self.side_menu = Entity(parent=self, position=window.left)
        # for key, value in self.state_handler.animations.items():
        #     MenuButton(parent=self.side_menu, text=key.title(), on_click=Func(setattr, self.state_handler, 'state', key), origin_x=-.5)
        # grid_layout(self.side_menu.children, max_x=1, spacing=(0,.01), origin=(-.5,0))
        tabs = ButtonGroup([f'{e.title(): ^24}' for e in self.state_handler.animations.keys()], parent=self, origin=(0,0), y=.45)
        def on_tab_changed():
            self.state_handler.state = tabs.value.strip().lower()
        tabs.on_value_changed = on_tab_changed
        Entity.ignore_paused = False
        # # options_back = MenuButton(parent=options_menu, text='Back', x=-.25, origin_x=-.5, on_click=Func(setattr, state_handler, 'state', 'main_menu'))


    def refresh_keybind_ui(self):
        ui_map = {}
        for key, actions in input_handler.rebinds.items():
            for action in actions:
                ui_map.setdefault(action, []).append(key)
        for action_name, bindings in ui_map.items():
            # print(action_name, bindings)
            row = self.rebind_fields.get(action_name, None)
            if not row:
                continue

            for x, slot in enumerate(row):
                slot.text = bindings[x] if x < len(bindings) else ''


    def reset_keybinds(self):
        input_handler.rebinds = self.original_keybinds
        self.refresh_keybind_ui()



    def save_options(self):
        lines = ['# auto generated by ursina\'s options menu']
        if self.rebind_fields.items():
            lines.append('\n# rebinds')
        for name, fields_row in self.rebind_fields.items():
            for field in fields_row:
                if not field.text.strip():
                    continue
                # only save if it's changed from the original
                if field.text == field.original:
                    continue
                if field.text == name:
                    continue

                input_handler.change_keybind(name, field.original.strip(), field.text)
                lines.append(f"input_handler.change_keybind('{name}', '{field.original.strip()}', '{field.text}')")


        lines.append('\n# window settings')
        lines.append(f'window.fullscreen = {window.fullscreen}')
        # lines.append(f'window.borderless = {window.borderless}')
        lines.append(f'window.monitor_index = {window.monitor_index}')
        lines.append( 'if not window.fullscreen:')
        lines.append(f'    window.size = {window.size.XY}')
        lines.append(f'window.vsync = {window.vsync}')


        lines.append('\n# audio')
        lines.append(f'Audio.volume_multiplier = {Audio.volume_multiplier}')
        for name, audio_group in audio.audio_groups.items():
            vol = audio_group.volume_multiplier
            lines.append(f'audio.audio_groups[\'{name}\'].volume_multiplier = {vol}')

        lines.append('\n# accessibility')
        lines.append(f'text_scale = {self.text_scale_slider.value}')
        lines.append(f'language = \'{self.language_menu.value}\'')

        text = '\n'.join(lines)
        if not self.save_folder:
            print_warning('options not saved, save_folder not set')
            return
        with (self.save_folder / self.settings_file_name).open('w') as f:
            f.write(text)

        print_on_screen(text='Saved', color=color.lime, position=Vec3(mouse.x, mouse.y+.025, -1000), origin=(0,0))


    def add_to_set(dictionary, key, value):
        if dictionary.get(key) is None:
            dictionary[key] = set()
        dictionary[key].add(value)

    def load_options(self, force_reload=False):
        if __class__.already_loaded_settings and not force_reload:
            return
        if not self.save_folder:
            print_warning('options not loaded, save_folder not set')
            return
        settings_file_path = self.save_folder / self.settings_file_name
        if not settings_file_path.exists():
            print(f'no settings file found at: {settings_file_path}')
            return

        allowed = dict(input_handler=input_handler, window=window, Audio=Audio, audio=audio, set=set)
        with settings_file_path.open('r') as f:
            data = f.read()
            # print('data:', data)

        exec(data, {'__builtins__': {}, '__name__':'exec'}, allowed)
        self.text_scale = allowed.get('text_scale', 1.0)
        print('load text_scale:', allowed.get('text_scale', None))
        self.language = allowed.get('language', None)
        print('loaded settings from:', settings_file_path)

        self.refresh_keybind_ui()
        self.vsync_toggle.value = 'On' if window.vsync else 'Off'
        __class__.already_loaded_settings = True


if __name__ == '__main__':
    from ursina import Ursina, window, Button, application
    app = Ursina()
    # Text.default_font = 'VeraMono.ttf'
    application.paused = True
    window.color = hsv(0, 0, 10/255)
    Button.default_color = color._24
    Button.default_highlight_color = color._32

    # ButtonGroup.default_selected_color = color.hex('#85a9f7')
    # ButtonGroup.default_selected_color = color.hex('#ff5eef')
    # ButtonGroup.default_selected_color = color.hex('#85a9f7')
    # color.text_color = hsv(240, 1, .8)
    # color.text_color = hsv(60, 0, 10/255)
    # Button.default_color

    from ursina import input_handler
    input_handler.bind('b',          'blink')
    input_handler.bind('b',          'submit')
    input_handler.bind('left mouse up',             'attack up')
    input_handler.bind('space',                     'jump')
    input_handler.bind('r',                         'hookshot')
    input_handler.bind('e',                         'open spell menu')
    input_handler.bind('e up',                      'close spell menu')
    input_handler.bind('f',                         'loot')
    input_handler.bind('gamepad right shoulder up', 'loot')

    # test with multiple keys bound
    # input_handler.bind('q',                         'open radial menu')
    # input_handler.bind('q up',                      'close radial menu')
    # input_handler.bind('gamepad right trigger',     'open radial menu')
    # input_handler.bind('gamepad right trigger up',  'close radial menu')

    options_menu = OptionsMenu(save_folder=Path('.'))
    # window.color = color._16
    background = Entity(parent=camera.ui, model='quad', texture='shore', scale=(camera.aspect_ratio,1), color=color.dark_gray, z=1, world_y=0)
    # Audio('chillstep_1.ogg', loop=True, group='music')

    def _input(key):
        combined_key = input_handler.get_combined_key(key)
        if combined_key == 'control+r':
            options_menu.refresh_keybind_ui()
    #     if combined_key == 'control+l':
    #         options_menu.load_options()
    #     if combined_key == 'control+s':
    #         options_menu.save_options()
    _ = Entity(input=_input, ignore_paused=True)


    app.run()
