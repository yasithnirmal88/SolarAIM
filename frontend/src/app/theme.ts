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

/** Ten shades around the accent #2F5D8A (index 6), used as Mantine's primary colour. */
const steel: MantineColorsTuple = [
  '#eef3f8',
  '#dbe5ef',
  '#b6cadf',
  '#8eadcc',
  '#6a92b9',
  '#4f7aa5',
  '#2f5d8a',
  '#274e75',
  '#1f3f5f',
  '#17304a',
]

const sans = '"IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif'
const mono = '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace'

export const theme = createTheme({
  primaryColor: 'steel',
  primaryShade: 6,
  colors: { steel },
  fontFamily: sans,
  fontFamilyMonospace: mono,
  fontSizes: { xs: '11px', sm: '12px', md: '13px', lg: '14px', xl: '16px' },
  lineHeights: { xs: '1.3', sm: '1.35', md: '1.4', lg: '1.4', xl: '1.4' },
  headings: {
    fontFamily: sans,
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '18px', lineHeight: '24px' },
      h2: { fontSize: '14px', lineHeight: '20px' },
      h3: { fontSize: '13px', lineHeight: '18px' },
      h4: { fontSize: '13px', lineHeight: '18px' },
    },
  },
  radius: { xs: '1px', sm: '2px', md: '3px', lg: '4px', xl: '4px' },
  defaultRadius: 'sm',
  spacing: { xs: '4px', sm: '8px', md: '12px', lg: '16px', xl: '24px' },
  shadows: {
    xs: 'none',
    sm: 'none',
    md: '0 2px 8px rgba(0, 0, 0, 0.16)',
    lg: '0 2px 8px rgba(0, 0, 0, 0.16)',
    xl: '0 2px 8px rgba(0, 0, 0, 0.16)',
  },
  cursorType: 'pointer',
  components: {
    TextInput: TextInput.extend({ defaultProps: { size: 'xs' } }),
    PasswordInput: PasswordInput.extend({ defaultProps: { size: 'xs' } }),
    NumberInput: NumberInput.extend({ defaultProps: { size: 'xs' } }),
    Textarea: Textarea.extend({ defaultProps: { size: 'xs' } }),
    Select: Select.extend({ defaultProps: { size: 'xs' } }),
    NativeSelect: NativeSelect.extend({ defaultProps: { size: 'xs' } }),
    Checkbox: Checkbox.extend({ defaultProps: { size: 'xs', radius: 'xs' } }),
    Switch: Switch.extend({ defaultProps: { size: 'xs', radius: 'xs' } }),
    Button: Button.extend({ defaultProps: { size: 'xs' } }),
    ActionIcon: ActionIcon.extend({ defaultProps: { size: 'sm', variant: 'subtle', color: 'gray' } }),
    SegmentedControl: SegmentedControl.extend({ defaultProps: { size: 'xs', radius: 'xs' } }),
    Progress: Progress.extend({ defaultProps: { size: 'sm', radius: 'xs', color: 'gray' } }),
    Tooltip: Tooltip.extend({ defaultProps: { radius: 'xs', color: 'dark' } }),
    Drawer: Drawer.extend({ defaultProps: { position: 'right', size: 400, radius: 0, shadow: 'md' } }),
    Badge: Badge.extend({ defaultProps: { radius: 'xs', variant: 'outline', color: 'gray' } }),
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
