export const DEMO_SALES_DATA = {
  status: "ready",
  published_version: 0,
  last_successful_refresh_at: null,
  history_start: "2026-11-12",
  history_end: "2026-12-11",
  source_event_count: 1284,
  metrics_available: true,
  filters: {},
  metrics: {
    deals_count: 276,
    budget_sum: 8735000,
    average_check: 31648.55,
    deals_with_addons: 92,
    share_deals_with_addons: 0.3333,
    average_daily_sales: 291166.67,
    area_sum: 48120,
    average_area: 174.35,
    price_per_m2: 181.43,
    known_budget_count: 276,
    change_budget: 1140000,
    change_budget_pct: 15.02,
    change_deals_count_pct: 8.66,
    change_average_check_pct: 5.85,
    previous_budget_sum: 7595000,
    addons_count: 245,
    addons_amount_available: true,
    addons_amount_sum: 1124500,
    addons_revenue_share_pct: 12.88,
    average_check_with_addons: 42860,
    average_check_without_addons: 25943,
    average_check_delta: 16917
  },
  events: [
    { event_type: "created", deals_count: 401, budget_sum: 11985000, known_budget_count: 387 },
    { event_type: "booked", deals_count: 328, budget_sum: 10140000, known_budget_count: 320 },
    { event_type: "completed", deals_count: 301, budget_sum: 9270000, known_budget_count: 298 },
    { event_type: "lost", deals_count: 91, budget_sum: 2865000, known_budget_count: 86 },
    { event_type: "cancelled", deals_count: 27, budget_sum: 812000, known_budget_count: 25 }
  ],
  daily: [18,24,21,28,31,16,19,27,34,26,22,30,37,29,25,32,41,28,23,35,38,27,31,44,36,29,40,33,39,48].map((thousands, index) => {
    const day = new Date(Date.UTC(2026, 10, 12 + index));
    return { event_date: day.toISOString().slice(0, 10), budget_sum: thousands * 1000, deals_count: Math.max(1, Math.round(thousands / 7)) };
  }),
  services: [
    { service_id: "demo-general", service_name: "Генеральная уборка", deals_count: 98, budget_sum: 3800000, known_budget_count: 98 },
    { service_id: "demo-maintenance", service_name: "Поддерживающая уборка", deals_count: 67, budget_sum: 1480000, known_budget_count: 67 },
    { service_id: "demo-deep", service_name: "Глубокая уборка", deals_count: 54, budget_sum: 1940000, known_budget_count: 54 },
    { service_id: "demo-after-repair", service_name: "После ремонта", deals_count: 31, budget_sum: 1200000, known_budget_count: 31 },
    { service_id: "demo-dry-clean", service_name: "Химчистка", deals_count: 26, budget_sum: 315000, known_budget_count: 26 }
  ],
  additional_services: [
    { service_id: "demo-furniture", service_name: "Химчистка мебели", deals_count: 48, quantity_sum: 126 },
    { service_id: "demo-windows", service_name: "Мойка окон", deals_count: 31, quantity_sum: 31 },
    { service_id: "demo-ac", service_name: "Чистка кондиционеров", deals_count: 22, quantity_sum: 24 },
    { service_id: "demo-appliances", service_name: "Техника внутри", deals_count: 17, quantity_sum: 64 }
  ],
  managers: [
    { manager_id: "demo-galina", manager_name: "Иванова Галина", deals_count: 82, budget_sum: 2640000, deals_with_addons: 31, deals_with_known_services: 82 },
    { manager_id: "demo-kristina", manager_name: "Белова Кристина", deals_count: 74, budget_sum: 2310000, deals_with_addons: 28, deals_with_known_services: 74 },
    { manager_id: "demo-darya", manager_name: "Павлова Дарья", deals_count: 68, budget_sum: 2080000, deals_with_addons: 21, deals_with_known_services: 68 },
    { manager_id: "demo-sergey", manager_name: "Черкасов Сергей", deals_count: 52, budget_sum: 1705000, deals_with_addons: 12, deals_with_known_services: 52 }
  ],
  filter_options: {
    managers: [
      { id: "demo-galina", label: "Иванова Галина" },
      { id: "demo-kristina", label: "Белова Кристина" },
      { id: "demo-darya", label: "Павлова Дарья" },
      { id: "demo-sergey", label: "Черкасов Сергей" }
    ],
    primary_services: [
      { id: "demo-general", label: "Генеральная уборка" },
      { id: "demo-maintenance", label: "Поддерживающая уборка" },
      { id: "demo-deep", label: "Глубокая уборка" },
      { id: "demo-after-repair", label: "После ремонта" },
      { id: "demo-dry-clean", label: "Химчистка" }
    ],
    additional_services: [
      { id: "demo-furniture", label: "Химчистка мебели" },
      { id: "demo-windows", label: "Мойка окон" },
      { id: "demo-ac", label: "Чистка кондиционеров" },
      { id: "demo-appliances", label: "Техника внутри" }
    ],
    service_directions: [{ id: "demo-home", label: "Квартиры и дома" }, { id: "demo-business", label: "Коммерческие помещения" }],
    premises_types: [{ id: "demo-apartment", label: "Квартира" }, { id: "demo-house", label: "Дом" }, { id: "demo-office", label: "Офис" }],
    sources: [{ id: "demo-phone", label: "Телефон" }, { id: "demo-site", label: "Сайт" }, { id: "demo-avito", label: "Авито" }, { id: "demo-messenger", label: "Мессенджеры" }],
    sales_directions: [{ id: "incoming", label: "Входящая" }, { id: "outgoing", label: "Исходящая" }, { id: "unknown", label: "Не определено" }],
    event_types: [
      { id: "created", label: "Новая сделка" },
      { id: "booked", label: "Записан на уборку" },
      { id: "completed", label: "Уборка состоялась" },
      { id: "won", label: "Успешно реализовано" },
      { id: "lost", label: "Проиграно" },
      { id: "cancelled", label: "Отменено" }
    ]
  }
} satisfies DashboardData;

export const DEMO_SALES_DETAILS: Row[] = [
  { deal_id: "DEMO-1048", deal_name: "ДЕМО · Генеральная уборка, квартира", event_date: "2026-12-11", manager_name: "Иванова Галина", current_budget: 48500, primary_service_name: "Генеральная уборка", additional_service_names: ["Химчистка дивана", "Мойка окон"], current_stage_name: "Успешно реализовано", source_event_id: "DEMO-EVENT-1048", deal_url: "#" },
  { deal_id: "DEMO-1039", deal_name: "ДЕМО · Поддерживающая уборка, дом", event_date: "2026-12-10", manager_name: "Белова Кристина", current_budget: 36200, primary_service_name: "Поддерживающая уборка", additional_service_names: ["Чистка кондиционера"], current_stage_name: "Успешно реализовано", source_event_id: "DEMO-EVENT-1039", deal_url: "#" },
  { deal_id: "DEMO-1026", deal_name: "ДЕМО · После ремонта, офис", event_date: "2026-12-09", manager_name: "Павлова Дарья", current_budget: 81500, primary_service_name: "После ремонта", additional_service_names: [], current_stage_name: "Успешно реализовано", source_event_id: "DEMO-EVENT-1026", deal_url: "#" },
  { deal_id: "DEMO-1015", deal_name: "ДЕМО · Глубокая уборка, квартира", event_date: "2026-12-08", manager_name: "Черкасов Сергей", current_budget: 59400, primary_service_name: "Глубокая уборка", additional_service_names: ["Химчистка матраса"], current_stage_name: "Успешно реализовано", source_event_id: "DEMO-EVENT-1015", deal_url: "#" },
  { deal_id: "DEMO-1007", deal_name: "ДЕМО · Генеральная уборка, дом", event_date: "2026-12-07", manager_name: "Иванова Галина", current_budget: 67300, primary_service_name: "Генеральная уборка", additional_service_names: ["Мойка окон"], current_stage_name: "Успешно реализовано", source_event_id: "DEMO-EVENT-1007", deal_url: "#" }
];

type Row = Record<string, unknown>;
type Choice = { id: string; label: string };
type DashboardData = {
  status: string;
  published_version: number;
  last_successful_refresh_at: string | null;
  history_start: string | null;
  history_end: string | null;
  source_event_count: number;
  metrics_available: boolean;
  filters: Record<string, string>;
  metrics: Record<string, number | boolean | null> | null;
  events: Row[];
  daily: Row[];
  services: Row[];
  additional_services: Row[];
  managers: Row[];
  filter_options: {
    managers: Choice[]; primary_services: Choice[]; additional_services: Choice[];
    service_directions: Choice[]; premises_types: Choice[]; sources: Choice[];
    sales_directions: Choice[]; event_types: Choice[];
  };
};
