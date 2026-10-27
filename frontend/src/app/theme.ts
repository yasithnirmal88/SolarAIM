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

/** Ten shades around the deep solar teal #0E7C86 (index 6), the brand accent and Mantine primary colour. */
const solar: MantineColorsTuple = [
  '#e7f4f5',
  '#c9e7ea',
  '#9fd4d9',
  '#6fbec5',
  '#43a7b0',
  '#22929c',
  '#0e7c86',
  '#0a5f67',
  '#084b52',
  '#06383d',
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
  radius: { xs: '2px', sm: '4px', md: '6px', lg: '6px', xl: '8px' },
  defaultRadius: 'md',
  spacing: { xs: '4px', sm: '8px', md: '12px', lg: '16px', xl: '24px' },
  shadows: {
    xs: '0 1px 2px rgba(16, 24, 40, 0.06)',
    sm: '0 1px 2px rgba(16, 24, 40, 0.06)',
    md: '0 8px 24px rgba(16, 24, 40, 0.14), 0 2px 4px rgba(16, 24, 40, 0.06)',
    lg: '0 8px 24px rgba(16, 24, 40, 0.14), 0 2px 4px rgba(16, 24, 40, 0.06)',
    xl: '0 8px 24px rgba(16, 24, 40, 0.14), 0 2px 4px rgba(16, 24, 40, 0.06)',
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
    SegmentedControl: SegmentedControl.extend({ defaultProps: { size: 'xs', radius: 'sm' } }),
    Progress: Progress.extend({ defaultProps: { size: 'sm', radius: 'xs', color: 'gray' } }),
    Tooltip: Tooltip.extend({ defaultProps: { radius: 'sm', color: 'dark' } }),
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
