import type {
  OverviewWidgetSize,
  OverviewWidgetSizeVariant,
  OverviewWidgetType
} from "@artem/contracts";
import type { IconName } from "../../icons";
import { appearanceSchemaFor, type AppearanceSchema } from "./appearanceConfig";

export type OverviewWidgetCategory = "Управление" | "Планирование" | "Дом" | "Состояние" | "Контекст";

export interface OverviewWidgetDefinition {
  readonly widgetType: OverviewWidgetType;
  readonly title: string;
  readonly shortTitle?: string;
  readonly category: OverviewWidgetCategory;
  readonly iconKey: IconName;
  readonly singleton: boolean;
  readonly minW: number;
  readonly minH: number;
  readonly maxW: number;
  readonly maxH: number;
  readonly defaultSizeVariant: OverviewWidgetSizeVariant;
  readonly sizes: Readonly<Partial<Record<OverviewWidgetSizeVariant, OverviewWidgetSize>>>;
  readonly fixtureCopy: string;
  readonly appearanceSchema: AppearanceSchema;
}

function definition(
  value: Omit<OverviewWidgetDefinition, "appearanceSchema">
): OverviewWidgetDefinition {
  return { ...value, appearanceSchema: appearanceSchemaFor(value.widgetType) };
}

/**
 * Fixed, source-owned Overview vocabulary. Layout data can select one of
 * these keys, but it cannot provide a renderer, URL, action, or binding.
 */
export const overviewWidgetRegistry: readonly OverviewWidgetDefinition[] = [
  definition({
    widgetType: "home.coffee-machine",
    title: "Кофемашина",
    shortTitle: "Кофе",
    category: "Дом",
    iconKey: "coffee",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 8,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 3 },
      standard: { w: 7, h: 4 },
      large: { w: 8, h: 5 }
    },
    fixtureCopy: "Структурный слот состояния и безопасного действия."
  }),
  definition({
    widgetType: "home.kettle",
    title: "Чайник",
    category: "Дом",
    iconKey: "drop",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 7,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 4 },
      standard: { w: 5, h: 4 },
      large: { w: 7, h: 5 },
      detail: { w: 7, h: 3 }
    },
    fixtureCopy: "Текущая температура и управление чайником."
  }),
  definition({
    widgetType: "home.light-strip",
    title: "Лента в зале",
    shortTitle: "Зал",
    category: "Дом",
    iconKey: "brightness",
    singleton: true,
    minW: 4, minH: 4, maxW: 8, maxH: 6,
    defaultSizeVariant: "standard",
    sizes: { compact: { w: 4, h: 4 }, standard: { w: 5, h: 4 }, large: { w: 8, h: 6 } },
    fixtureCopy: "Управление цветом и яркостью ленты."
  }),
  definition({
    widgetType: "home.bedroom-light-strip",
    title: "Лента в спальне",
    shortTitle: "Спальня",
    category: "Дом",
    iconKey: "moon",
    singleton: true,
    minW: 4, minH: 4, maxW: 8, maxH: 6,
    defaultSizeVariant: "standard",
    sizes: { compact: { w: 4, h: 4 }, standard: { w: 5, h: 4 }, large: { w: 8, h: 6 } },
    fixtureCopy: "Управление цветом и яркостью ленты."
  }),
  definition({
    widgetType: "home.climate",
    title: "Кондиционер",
    shortTitle: "Климат",
    category: "Дом",
    iconKey: "thermometer",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 8,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 5 },
      standard: { w: 7, h: 3 },
      large: { w: 8, h: 5 }
    },
    fixtureCopy: "Состояние и безопасное управление кондиционером."
  }),
  definition({
    widgetType: "home.station-mini-2",
    title: "Станция Mini 2",
    shortTitle: "Станция",
    category: "Дом",
    iconKey: "music",
    singleton: true,
    minW: 4,
    minH: 4,
    maxW: 7,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: { compact: { w: 4, h: 4 }, standard: { w: 5, h: 4 }, large: { w: 7, h: 5 } },
    fixtureCopy: "Фиксированные команды для Станции Mini 2."
  }),
  definition({
    widgetType: "home.television",
    title: "Телевизор",
    shortTitle: "ТВ",
    category: "Дом",
    iconKey: "television", singleton: true,
    minW: 4, minH: 3, maxW: 7, maxH: 5,
    defaultSizeVariant: "standard",
    sizes: { compact: { w: 4, h: 4 }, standard: { w: 5, h: 4 }, large: { w: 7, h: 5 }, detail: { w: 7, h: 3 } },
    fixtureCopy: "Локальное управление телевизором."
  }),
  definition({
    widgetType: "system.rog-g703-operational",
    title: "ASUS ROG G703GI",
    shortTitle: "ASUS",
    category: "Управление",
    iconKey: "system",
    singleton: true,
    minW: 6,
    minH: 1,
    maxW: 12,
    maxH: 2,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 6, h: 1 },
      standard: { w: 12, h: 1 },
      detail: { w: 6, h: 2 }
    },
    fixtureCopy: "Структурный слот операционного состояния."
  }),
  definition({
    widgetType: "planning.summary",
    title: "Планирование",
    shortTitle: "Дела",
    category: "Планирование",
    iconKey: "calendar",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 7,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 3 },
      standard: { w: 5, h: 4 },
      large: { w: 7, h: 5 }
    },
    fixtureCopy: "Структурный слот ближайших дел без фиктивных счётчиков."
  }),
  definition({
    widgetType: "system.health-summary",
    title: "Состояние сервисов",
    shortTitle: "Сервисы",
    category: "Состояние",
    iconKey: "services",
    singleton: true,
    minW: 5,
    minH: 2,
    maxW: 7,
    maxH: 3,
    defaultSizeVariant: "compact",
    sizes: {
      compact: { w: 5, h: 2 },
      large: { w: 7, h: 3 }
    },
    fixtureCopy: "Структурный слот агрегированного состояния."
  }),
  definition({
    widgetType: "weather.alert",
    title: "Погодное предупреждение",
    shortTitle: "Погода",
    category: "Контекст",
    iconKey: "weather",
    singleton: true,
    minW: 4,
    minH: 1,
    maxW: 6,
    maxH: 2,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 1 },
      standard: { w: 6, h: 2 }
    },
    fixtureCopy: "Структурный слот для значимого предупреждения."
  }),
  definition({
    widgetType: "planning.calendar-agenda",
    title: "Повестка календаря",
    shortTitle: "Календарь",
    category: "Планирование",
    iconKey: "calendar",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 8,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 3 },
      standard: { w: 6, h: 4 },
      large: { w: 8, h: 5 }
    },
    fixtureCopy: "Структурный слот read-only повестки."
  }),
  definition({
    widgetType: "planning.task-list",
    title: "Список задач",
    shortTitle: "Задачи",
    category: "Планирование",
    iconKey: "tasks",
    singleton: true,
    minW: 4,
    minH: 3,
    maxW: 8,
    maxH: 5,
    defaultSizeVariant: "standard",
    sizes: {
      compact: { w: 4, h: 3 },
      standard: { w: 6, h: 4 },
      large: { w: 8, h: 5 }
    },
    fixtureCopy: "Структурный слот read-only списка задач."
  })
] as const;

const overviewWidgetMap = new Map<string, OverviewWidgetDefinition>(
  overviewWidgetRegistry.map((widget) => [widget.widgetType, widget])
);

export function getOverviewWidgetDefinition(widgetType: string): OverviewWidgetDefinition | null {
  return overviewWidgetMap.get(widgetType) ?? null;
}

export function resolveOverviewWidgetSize(
  widget: OverviewWidgetDefinition,
  sizeVariant: string
): OverviewWidgetSize | null {
  const size = widget.sizes[sizeVariant as OverviewWidgetSizeVariant];
  return size ? { ...size } : null;
}
