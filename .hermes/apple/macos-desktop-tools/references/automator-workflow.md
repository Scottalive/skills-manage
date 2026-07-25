# Automator Quick Action — Keyboard Shortcut Binding

Template for creating a macOS Service (Quick Action) that can be bound to a
global keyboard shortcut via System Settings → Keyboard → Shortcuts → Services.

## Directory structure

```
~/Library/Services/My Action Name.workflow/
└── Contents/
    ├── document.wflow    # The workflow definition (XML plist)
    └── Info.plist        # Service registration
```

## document.wflow

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>AMApplicationBuild</key>
	<string>522.1</string>
	<key>AMApplicationVersion</key>
	<string>2.10</string>
	<key>AMDocumentVersion</key>
	<string>2</string>
	<key>actions</key>
	<array>
		<dict>
			<key>action</key>
			<dict>
				<key>AMAccepts</key>
				<dict>
					<key>Container</key>
					<string>List</string>
					<key>Optional</key>
					<true/>
					<key>Types</key>
					<array>
						<string>com.apple.cocoa.string</string>
					</array>
				</dict>
				<key>AMActionVersion</key>
				<string>2.0.3</string>
				<key>AMApplication</key>
				<array><string>Automator</string></array>
				<key>ActionBundleIdentifier</key>
				<string>com.apple.RunShellScript</string>
				<key>ActionLabel</key>
				<string>Run Shell Script</string>
				<key>BundleIdentifier</key>
				<string>com.apple.Automator.RunShellScript</string>
				<key>Parameters</key>
				<dict>
					<key>COMMAND_STRING</key>
					<string>REPLACE_WITH_YOUR_COMMAND</string>
					<key>CheckedForUserDefaultShell</key>
					<true/>
					<key>inputMethod</key>
					<integer>1</integer>
					<key>shell</key>
					<string>/bin/zsh</string>
					<key>source</key>
					<string></string>
				</dict>
			</dict>
			<key>isViewVisible</key>
			<true/>
		</dict>
	</array>
	<key>connectors</key>
	<dict/>
	<key>description</key>
	<string>REPLACE_WITH_DESCRIPTION</string>
	<key>inputType</key>
	<integer>0</integer>
	<key>outputType</key>
	<integer>0</integer>
</dict>
</plist>
```

## Info.plist

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>NSServices</key>
	<array>
		<dict>
			<key>NSMenuItem</key>
			<dict>
				<key>default</key>
				<string>REPLACE_WITH_MENU_TITLE</string>
			</dict>
			<key>NSMessage</key>
			<string>runWorkflowAsService</string>
			<key>NSRequiredContext</key>
			<dict/>
		</dict>
	</array>
</dict>
</plist>
```

## Placeholders to replace

| Placeholder | Example | Notes |
|-------------|---------|-------|
| `REPLACE_WITH_YOUR_COMMAND` | `/usr/local/bin/screen-translate` | The shell command to run |
| `REPLACE_WITH_DESCRIPTION` | `选中区域 OCR 翻译` | Appears in Automator |
| `REPLACE_WITH_MENU_TITLE` | `屏幕划区翻译` | Appears in Services menu + keyboard shortcuts list |

## After creation

The service may need a logout/login or `killall -KILL pbs` to appear in
System Settings → Keyboard → Keyboard Shortcuts → Services → General.

If it doesn't appear after that, the XML format may be incompatible with
the macOS version. Fall back to the `osacompile` approach (see SKILL.md).

## osacompile fallback (simpler, but no hotkey binding)

```bash
osacompile -o /Applications/MyTool.app \
  -e 'do shell script "/usr/local/bin/my-tool > /dev/null 2>&1 &"'
```

The resulting `.app` is discoverable via Spotlight, can be pinned to Dock,
and can be launched by third-party hotkey tools (Raycast, Alfred, etc.).
