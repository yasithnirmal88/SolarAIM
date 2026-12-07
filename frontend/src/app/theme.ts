import {
  ActionIcon,
  Badge,
  Button,
  Checkbox,
  createTheme,
  Drawer,
  NativeSelect,
  NumberInput,
  PasswordInput,
  Progress,
  SegmentedControl,
  Select,
  Switch,
  Table,
  Textarea,
  TextInput,
  Tooltip,
  type MantineColorsTuple,
} from '@mantine/core'

/** Ten shades around the solar teal #0f7c86 (index 6), the brand accent and Mantine primary colour. */
const solar: MantineColorsTuple = [
  '#e6f5f6',
  '#c8e9eb',
  '#9dd7db',
  '#6ec1c8',
  '#45abb4',
  '#24949e',
  '#0f7c86',
  '#0a626a',
  '#084d55',
  '#063a40',
]

/** Control-room navy greys for Mantine's dark scheme (0 = lightest text, 7 = body, 9 = deepest). */
const dark: MantineColorsTuple = [
  '#dfe5ee',
  '#b9c2cf',
  '#8f9aab',
  '#66728a',
  '#334058',
  '#263247',
  '#1a2435',
  '#121a27',
  '#0d141f',
  '#090e16',
]

const sans = '"IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif'
const mono = '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace'

export const theme = createTheme({
  primaryColor: 'solar',
  primaryShade: 6,
  colors: { solar, dark },
  fontFamily: sans,
  fontFamilyMonospace: mono,
  fontSizes: { xs: '12px', sm: '13px', md: '15px', lg: '16px', xl: '18px' },
  lineHeights: { xs: '1.4', sm: '1.45', md: '1.5', lg: '1.5', xl: '1.5' },
  headings: {
    fontFamily: sans,
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '26px', lineHeight: '32px' },
      h2: { fontSize: '19px', lineHeight: '26px' },
      h3: { fontSize: '16px', lineHeight: '24px' },
      h4: { fontSize: '15px', lineHeight: '22px' },
    },
  },
  radius: { xs: '4px', sm: '6px', md: '8px', lg: '12px', xl: '16px' },
  defaultRadius: 'md',
  spacing: { xs: '4px', sm: '8px', md: '12px', lg: '16px', xl: '24px' },
  shadows: {
    xs: '0 1px 2px rgba(15, 23, 42, 0.06)',
    sm: '0 1px 3px rgba(15, 23, 42, 0.08)',
    md: '0 10px 28px rgba(15, 23, 42, 0.14), 0 2px 6px rgba(15, 23, 42, 0.06)',
    lg: '0 10px 28px rgba(15, 23, 42, 0.14), 0 2px 6px rgba(15, 23, 42, 0.06)',
    xl: '0 10px 28px rgba(15, 23, 42, 0.14), 0 2px 6px rgba(15, 23, 42, 0.06)',
  },
  cursorType: 'pointer',
  components: {
    TextInput: TextInput.extend({ defaultProps: { size: 'sm' } }),
    PasswordInput: PasswordInput.extend({ defaultProps: { size: 'sm' } }),
    NumberInput: NumberInput.extend({ defaultProps: { size: 'sm' } }),
    Textarea: Textarea.extend({ defaultProps: { size: 'sm' } }),
    Select: Select.extend({ defaultProps: { size: 'sm' } }),
    NativeSelect: NativeSelect.extend({ defaultProps: { size: 'sm' } }),
    Checkbox: Checkbox.extend({ defaultProps: { size: 'sm', radius: 'sm' } }),
    Switch: Switch.extend({ defaultProps: { size: 'sm', radius: 'sm' } }),
    Button: Button.extend({ defaultProps: { size: 'sm' } }),
    ActionIcon: ActionIcon.extend({ defaultProps: { size: 'md', variant: 'subtle', color: 'gray' } }),
    SegmentedControl: SegmentedControl.extend({ defaultProps: { size: 'sm', radius: 'md' } }),
    Progress: Progress.extend({ defaultProps: { size: 'sm', radius: 'sm', color: 'gray' } }),
    Tooltip: Tooltip.extend({ defaultProps: { radius: 'md', color: 'dark' } }),
    Drawer: Drawer.extend({ defaultProps: { position: 'right', size: 440, radius: 0, shadow: 'md' } }),
    Badge: Badge.extend({ defaultProps: { radius: 'sm', size: 'md', variant: 'outline', color: 'gray' } }),
    Table: Table.extend({
      defaultProps: {
        verticalSpacing: 0,
        horizontalSpacing: 8,
        highlightOnHover: true,
        stickyHeader: true,
        withRowBorders: true,
      },
    }),
  },
})
