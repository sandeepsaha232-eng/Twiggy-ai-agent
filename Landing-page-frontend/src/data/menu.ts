import type { BlogArticle, Dish, FaqItem, PromoCode } from '../types';

export const HERO_SUSHI_IMAGE = '/src/assets/images/hero_sushi_platter_1797851007623.jpg';

export const FREE_DELIVERY_THRESHOLD = 45;
export const STANDARD_DELIVERY_FEE = 4.5;
export const TAX_RATE = 0.0825;

export const PROMO_CODES: PromoCode[] = [
  {
    code: 'LUNAFIRST',
    discountPercent: 15,
    description: '15% off (simulated coupon)',
    minSubtotal: 20,
  },
  {
    code: 'FRESH10',
    discountPercent: 10,
    description: '10% off orders over $35',
    minSubtotal: 35,
  },
];

export const FEATURE_PILLARS = [
  {
    id: 'organic',
    icon: 'leaf' as const,
    title: 'Discovery & Value Engine',
    description:
      'Conversational ordering for diet, allergens, city, and budget, with simulated price checks and coupons across a synthetic catalogue.',
    elevated: false,
  },
  {
    id: 'chefs',
    icon: 'chef' as const,
    title: 'Genie Feast & Control',
    description:
      'Plan group meals with Smart Portions, inspect tool actions in your live smart cart, and confirm explicitly before any order.',
    elevated: true,
  },
  {
    id: 'fresh',
    icon: 'clock' as const,
    title: 'Calendar & Guardian',
    description:
      'Designed to schedule meals ahead, track status updates, and suggest recovery options for delayed or cancelled orders.',
    elevated: false,
  },
];

export const DISHES: Dish[] = [
  {
    id: 'luna-maki-platter',
    name: 'Luna House Maki Platter',
    category: 'Sushi Rolls',
    description:
      'Seven signature thick-cut nori rolls with wild salmon, pickled carrot, crisp cucumber, and warm seasoned koshihikari rice.',
    price: 21.0,
    prepMinutes: 14,
    calories: 560,
    image: HERO_SUSHI_IMAGE,
    dietary: ['Chef Pick'],
    spiceSelectable: true,
    featured: true,
    addons: [
      { id: 'fresh-wasabi', label: 'Grated Fresh Wasabi', price: 2.0 },
      { id: 'pickled-ginger', label: 'Extra House Ginger', price: 1.0 },
      { id: 'yuzu-soy', label: 'Citrus Yuzu Soy Dip', price: 1.5 },
    ],
  },
  {
    id: 'emerald-dragon-roll',
    name: 'Emerald Dragon Roll',
    category: 'Sushi Rolls',
    description:
      'Crispy shrimp tempura wrapped in rice and fanned avocado, finished with aged unagi glaze and toasted white sesame.',
    price: 18.5,
    prepMinutes: 15,
    calories: 510,
    image: '/src/assets/images/dish_dragon_maki_1797851006560.jpg',
    dietary: ['Chef Pick'],
    spiceSelectable: true,
    addons: [
      { id: 'spicy-mayo', label: 'Togarashi Kewpie Drizzle', price: 1.5 },
      { id: 'extra-avocado', label: 'Extra Sliced Avocado', price: 2.5 },
      { id: 'crispy-shallots', label: 'Crispy Garlic Shallots', price: 1.25 },
    ],
  },
  {
    id: 'golden-miso-ramen',
    name: 'Golden Miso Tonkotsu Ramen',
    category: 'Signature Bowls',
    description:
      'Slow-simmered golden miso broth, springy alkaline noodles, seared chashu, jammy ajitama egg, bamboo shoots, and toasted nori.',
    price: 19.0,
    prepMinutes: 16,
    calories: 690,
    image: '/src/assets/images/dish_miso_ramen_1797851007520.jpg',
    dietary: ['Spicy', 'Chef Pick'],
    spiceSelectable: true,
    featured: true,
    addons: [
      { id: 'extra-egg', label: 'Extra Ajitama Egg', price: 2.25 },
      { id: 'chili-crisp', label: 'House Chili Crisp', price: 1.5 },
      { id: 'extra-noodles', label: 'Extra Kaedama Noodles', price: 3.0 },
    ],
  },
  {
    id: 'coastal-salmon-poke',
    name: 'Coastal Salmon Poke Bowl',
    category: 'Signature Bowls',
    description:
      'Sushi-grade cubed Atlantic salmon, ripe avocado, crisp cucumber ribbons, shelled edamame, and sesame dressing over warm rice.',
    price: 17.5,
    prepMinutes: 12,
    calories: 540,
    image: '/src/assets/images/dish_salmon_poke_1797851007168.jpg',
    dietary: [],
    spiceSelectable: true,
    addons: [
      { id: 'brown-rice', label: 'Swap to Forbidden Black Rice', price: 1.5 },
      { id: 'seaweed-salad', label: 'Wakame Seaweed Salad', price: 2.75 },
      { id: 'extra-salmon', label: 'Double Salmon Portion', price: 5.0 },
    ],
  },
  {
    id: 'jade-spinach-dumplings',
    name: 'Jade Spinach Crystal Dumplings',
    category: 'Small Plates',
    description:
      'Seven hand-pleated translucent spinach wrappers filled with shiitake mushrooms, water chestnut, and ginger, served with chili soy.',
    price: 12.5,
    prepMinutes: 11,
    calories: 320,
    image: '/src/assets/images/dish_jade_dumplings_1797851007533.jpg',
    dietary: ['Vegetarian', 'Spicy'],
    spiceSelectable: true,
    addons: [
      { id: 'black-vinegar', label: 'Aged Chinkiang Vinegar', price: 1.0 },
      { id: 'extra-chili', label: 'Extra Chili Crisp Dip', price: 1.5 },
    ],
  },
  {
    id: 'ceremonial-matcha-yuzu',
    name: 'Iced Ceremonial Matcha & Yuzu',
    category: 'Drinks',
    description:
      'First-harvest Uji matcha whisked cold over creamy oat milk, lifted with a bright aromatic touch of pressed Kochi yuzu.',
    price: 7.5,
    prepMinutes: 5,
    calories: 140,
    image: '/src/assets/images/dish_matcha_yuzu_1797851009516.jpg',
    dietary: ['Vegetarian'],
    spiceSelectable: false,
    addons: [
      { id: 'honey-yuzu', label: 'Yuzu Honey Pearl Add-in', price: 1.5 },
      { id: 'extra-shot', label: 'Double Matcha Whisk', price: 2.0 },
    ],
  },
];

export const BLOG_ARTICLES: BlogArticle[] = [
  {
    id: 'rice-temperature-craft',
    category: 'How It Works',
    readTime: 'Project guide',
    date: 'Draft note',
    title: 'How AI Is Changing Food Ordering — And What to Ask Genie',
    excerpt:
      'Explore the 4-step workflow, example prompts, dietary and allergen limits, and how Value Engine compares simulated offers.',
    body: [
      'Genie assists. You decide. Twiggy Genie is built around four principles: Intelligence (understands what you want), Transparency (shows which tools it uses), Personalization (adapts to your diet, allergens, city, and budget), and Control (never completes a purchase without your approval).',
      'How it works in four steps: (1) Tell Genie what you need in everyday language—cravings, budget, dietary preferences, and delivery needs. (2) Let Genie search available options from the catalogue using Model Context Protocol (MCP) tool connections. (3) Review your live smart cart, availability, and applicable charges. (4) Confirm and order explicitly.',
      'Example requests Genie is designed to interpret: "Find me a spicy vegetarian meal under ₹300." · "I want a high-protein paneer meal." · "Find food for four people within ₹1,000." · "Schedule my dinner for 8 PM." · "Find a meal without peanuts." · "Find the best available offers for my order." (These prompts illustrate intent; the current preview catalogue uses synthetic sample dishes priced in USD.)',
      'Eat smart & allergen awareness: Value Engine explores deals, simulated coupons, and applicable-charge comparisons so you can weigh budget choices before checkout. Dietary personalization and allergen checks rely strictly on available ingredient data—Twiggy Genie cannot guarantee a dish is allergen-free or free from cross-contact, so always confirm with the restaurant.',
      'Note on current status: These descriptions reflect documented project capabilities rather than a live-service guarantee. Price comparisons and coupons are simulated, the catalogue is synthetic, and live payment integration plus some live-model evaluations are still pending.',
    ],
    featuredDishId: 'luna-maki-platter',
    image: '/src/assets/images/dish_dragon_maki_1797851006560.jpg',
  },
  {
    id: 'twelve-hour-miso-broth',
    category: 'Planning',
    readTime: 'Project guide',
    date: 'Draft note',
    title: 'Genie Feast, Smart Portions, Calendar & Guardian',
    excerpt:
      'How group meals, portion estimates, scheduled ordering, and order recovery assistance fit into the Twiggy Genie project.',
    body: [
      'Genie Feast & Smart Portions: Ordering for a group means balancing multiple dietary preferences, requirements, and one shared budget. Genie Feast is designed to coordinate group meals alongside Smart Portions—suitable quantity and portion estimates based on the number of people eating.',
      'Genie Calendar: Built for planning meals ahead of time and scheduling food orders around your daily routine. Scheduling is documented as part of the project scope; actual fulfillment timing depends on future live restaurant integrations.',
      'Meet Genie Guardian: Intelligent order monitoring designed to identify delayed, cancelled, or disrupted orders and suggest practical recovery or replacement options.',
      'Transparent AI actions & core workflow: Across these features, Twiggy Genie aims to keep a live smart cart you can adjust manually, visible MCP tool actions, transparent pre-checkout charge review, and human-in-the-loop approval before any order proceeds.',
      'Realistic preview note: Payment processing, live order tracking feeds, and formal cancellation/refund policies are not live yet. Treat Feast, Calendar, Value Engine, and Guardian as project capabilities under development rather than guaranteed live services.',
    ],
    featuredDishId: 'golden-miso-ramen',
    image: '/src/assets/images/dish_miso_ramen_1797851007520.jpg',
  },
  {
    id: 'uji-matcha-ritual',
    category: 'Trust & FAQ',
    readTime: 'Project guide',
    date: 'Draft note',
    title: 'Trust, Safety & Frequently Asked Questions',
    excerpt:
      'Direct answers on approval, cart control, allergens, AI accuracy, budgets, payments, refunds, privacy, and order issues.',
    body: [
      'Can Genie place an order without my permission? No. Human-in-the-loop approval is required before an order is placed. What if Genie misunderstands my request? You can rephrase your prompt, check visible tool actions, and change any selection before confirming. Can I manually control my cart? Yes—add, remove, customize, or adjust quantities directly at any time.',
      'What happens if an item becomes unavailable? The workflow is intended to flag unavailable items during review so you can pick a replacement before confirming. Can Genie understand my dietary preferences? Yes, it is designed to filter requests around diet, city, and budget using available catalogue metadata. Can Genie find high-protein meals? Yes when nutritional or description fields exist, though the synthetic preview catalogue has limited macro detail.',
      'Can Genie guarantee that my food is allergen-free? No. Allergen checks only reflect available ingredient information and cannot guarantee absence of allergens or cross-contact—always verify directly with the restaurant. Does Genie always give accurate information? No. AI responses can be imperfect, and some live-model evaluations are still pending, so review every item, charge, and preference carefully.',
      'Will Genie stay within my budget? Budget limits guide filtering and simulated offer checks, and you should verify final applicable charges in the cart. Are there hidden charges? Pricing is designed to show applicable charges before checkout; in this preview, prices, comparisons, and coupons are simulated. What happens if my payment fails? Live payment integration is still pending, so this preview does not process real payments.',
      'Can I cancel an order or request a refund? Live cancellation and refund policies are not yet published; Genie Guardian outlines recovery ideas for delayed or cancelled orders as a project capability. What happens if there is a problem with my order? Guardian is designed to identify issues and suggest recovery or replacement options once connected to live order status.',
      'How does Genie make decisions? An AI agent maps natural-language requests to Model Context Protocol (MCP) tools for restaurants, menus, carts, and orders. Can I see what Genie is doing? Yes—real-time tool visibility is a core design goal so actions stay transparent. What happens to my personal information? Formal privacy terms and live backend storage are not published yet; in this preview, cart items, demo profile data, and contact notes stay local in your browser.',
      'Can Genie plan meals for multiple people? Yes—Genie Feast and Smart Portions are designed for shared budgets, group preferences, and headcount estimates. Can I schedule an order for later? Yes—Genie Calendar covers planned and scheduled ordering as a project capability rather than a guaranteed live service.',
    ],
    featuredDishId: 'ceremonial-matcha-yuzu',
    image: '/src/assets/images/dish_matcha_yuzu_1797851009516.jpg',
  },
];

export const ABOUT_STATS = [
  { value: 'Control', label: 'Human-in-the-loop approval before any order' },
  { value: 'Transparent', label: 'Visible MCP tools & simulated pricing' },
  { value: 'Flexible', label: 'Diet, allergens, Feast groups & Calendar' },
];

export const FAQ_ITEMS: FaqItem[] = [
  {
    id: 'order-permission',
    category: 'Orders & Cart',
    question: 'Can Genie place an order without my permission?',
    answer:
      'No. Twiggy Genie is built around human-in-the-loop approval, so you review your cart, items, and applicable charges and explicitly confirm before any order proceeds.',
  },
  {
    id: 'misunderstands-request',
    category: 'How It Works',
    question: 'What if Genie misunderstands my request?',
    answer:
      'You can rephrase your request, check which tools Genie used when visible, and change or remove any suggested item before confirming your order.',
  },
  {
    id: 'manual-cart-control',
    category: 'Orders & Cart',
    question: 'Can I manually control my cart?',
    answer:
      'Yes. You can add, remove, customize, or update item quantities directly in the cart at any time alongside conversational suggestions.',
  },
  {
    id: 'item-unavailable',
    category: 'Orders & Cart',
    question: 'What happens if an item becomes unavailable?',
    answer:
      'The workflow is designed to surface unavailable items during cart review so you can select a replacement or adjust your order before confirming.',
  },
  {
    id: 'dietary-preferences',
    category: 'Diet & Safety',
    question: 'Can Genie understand my dietary preferences?',
    answer:
      'Yes, it is designed to filter options around preferences such as diet, allergens, city, and budget using whatever metadata is available in the catalogue.',
  },
  {
    id: 'allergen-guarantee',
    category: 'Diet & Safety',
    question: 'Can Genie guarantee that my food is allergen-free?',
    answer:
      'No. Allergen checks only reflect available ingredient information and cannot rule out missing data or kitchen cross-contact. Always confirm allergens directly with the restaurant.',
  },
  {
    id: 'high-protein-meals',
    category: 'Diet & Safety',
    question: 'Can Genie find high-protein meals?',
    answer:
      'It can look for high-protein dishes when nutrition or ingredient descriptions are provided, though the current synthetic preview catalogue contains limited nutritional detail.',
  },
  {
    id: 'stay-within-budget',
    category: 'Pricing & Policies',
    question: 'Will Genie stay within my budget?',
    answer:
      'Budget limits guide dish filtering and simulated offer checks. Always verify the final item prices and applicable charges during cart review before confirming.',
  },
  {
    id: 'hidden-charges',
    category: 'Pricing & Policies',
    question: 'Are there hidden charges?',
    answer:
      'Pre-checkout transparency is a core goal so you can review applicable charges before approving. In this preview, prices, comparisons, and coupons are simulated on a synthetic catalogue.',
  },
  {
    id: 'payment-fails',
    category: 'Pricing & Policies',
    question: 'What happens if my payment fails?',
    answer:
      'Live payment integration is still pending in this project, so this preview does not charge cards or process real payments.',
  },
  {
    id: 'cancel-or-refund',
    category: 'Pricing & Policies',
    question: 'Can I cancel an order or request a refund?',
    answer:
      'Live cancellation and refund policies are not published yet. As a project capability, Genie Guardian outlines recovery suggestions for delayed or cancelled orders rather than a live refund guarantee.',
  },
  {
    id: 'how-genie-decides',
    category: 'How It Works',
    question: 'How does Genie make decisions?',
    answer:
      'An AI agent translates natural-language requests into structured Model Context Protocol (MCP) tool calls covering restaurant, menu, cart, and ordering actions based on your preferences.',
  },
  {
    id: 'see-what-genie-does',
    category: 'How It Works',
    question: 'Can I see what Genie is doing?',
    answer:
      'Real-time tool visibility is a core design goal of the project, letting users see which tools Genie runs rather than treating suggestions as a black box.',
  },
  {
    id: 'always-accurate',
    category: 'How It Works',
    question: 'Does Genie always give accurate information?',
    answer:
      'No. AI outputs can be imperfect, and some live-model evaluations are still pending. Always double-check dishes, ingredients, prices, and order details before confirming.',
  },
  {
    id: 'personal-information',
    category: 'Pricing & Policies',
    question: 'What happens to my personal information?',
    answer:
      'Formal privacy terms and live backend storage are not published yet. In this preview, your cart, demo sign-in profile, order history, and contact form notes stay local in your browser.',
  },
  {
    id: 'plan-for-multiple-people',
    category: 'Orders & Cart',
    question: 'Can Genie plan meals for multiple people?',
    answer:
      'Yes, as a documented project capability: Genie Feast and Smart Portions are designed to balance group dietary preferences, shared budgets, and portion estimates by headcount.',
  },
  {
    id: 'schedule-order-later',
    category: 'Orders & Cart',
    question: 'Can I schedule an order for later?',
    answer:
      'Genie Calendar is designed for planning meals ahead and scheduling orders around your routine. Live scheduling availability depends on future restaurant integrations.',
  },
  {
    id: 'problem-with-order',
    category: 'Orders & Cart',
    question: 'What happens if there is a problem with my order?',
    answer:
      'Genie Guardian is designed to monitor order issues and suggest recovery or replacement options for delayed or cancelled orders. Live support channels will be added once verified.',
  },
];
