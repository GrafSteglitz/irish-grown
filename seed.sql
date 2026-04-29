-- seed.sql - populate Irish Grown tables with test data
-- Run AFTER schema.sql against the irish_grown database as a superuser.
-- Idempotent: uses ON CONFLICT DO NOTHING throughout.

BEGIN;

-- Markets
INSERT INTO markets (id, name, county, town, address, latitude, longitude, days, open_time, frequency, description)
VALUES
  ('temple_bar', 'Temple Bar Food Market', 'Dublin', 'Dublin City', 'Meeting House Square, Temple Bar, Dublin 2', 53.3456, -6.2675, '{"Saturday","Sunday"}'::TEXT[], '10:00am – 4:30pm', 'weekly', 'One of Dublin''s most beloved food markets, nestled in the cultural heart of Temple Bar. Over 30 artisan stalls offering fresh produce, baked goods, street food, and specialty Irish products.'),
  ('dun_laoghaire', 'Dún Laoghaire Farmers Market', 'Dublin', 'Dún Laoghaire', 'People''s Park, Dún Laoghaire', 53.293, -6.1384, '{"Sunday"}'::TEXT[], '11:00am – 4:00pm', 'weekly', 'A popular Sunday market in the leafy People''s Park, featuring local producers, organic vegetables, artisan cheeses, breads, and seasonal Irish produce.'),
  ('marlay_park', 'Marlay Park Farmers Market', 'Dublin', 'Rathfarnham', 'Marlay Park, Rathfarnham, Dublin 16', 53.2823, -6.2607, '{"Saturday"}'::TEXT[], '10:00am – 4:00pm', 'weekly', 'Set against the backdrop of Marlay Park''s stunning Georgian house and grounds, this Saturday market brings together the best of south Dublin''s local food producers.'),
  ('cork_english_market', 'Cork English Market', 'Cork', 'Cork City', 'Princes Street / Grand Parade, Cork City', 51.8985, -8.4756, '{"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"}'::TEXT[], '8:00am – 6:00pm', 'weekly', 'Ireland''s oldest covered market, operating since 1788. A living institution with over 140 traders selling everything from local fish and artisan cheeses to traditional tripe and drisheen.'),
  ('mahon_point', 'Mahon Point Farmers Market', 'Cork', 'Mahon', 'Mahon Point Shopping Centre, Cork', 51.8849, -8.4237, '{"Thursday"}'::TEXT[], '10:00am – 2:00pm', 'weekly', 'Cork''s largest outdoor farmers market, running every Thursday with over 60 stalls of local food, crafts, and seasonal produce from County Cork and beyond.'),
  ('midleton', 'Midleton Farmers Market', 'Cork', 'Midleton', 'Main Street, Midleton, Co. Cork', 51.9143, -8.1729, '{"Saturday"}'::TEXT[], '9:00am – 1:00pm', 'weekly', 'A vibrant Saturday market in the heart of East Cork, celebrated for exceptional local produce, artisan cheeses, organic vegetables, and the famous Ballymaloe region''s food culture.'),
  ('galway_city', 'Galway City Market', 'Galway', 'Galway City', 'Church Lane / Shop Street area, Galway City', 53.2743, -9.0497, '{"Saturday","Sunday"}'::TEXT[], '8:00am – 6:00pm', 'weekly', 'Galway''s iconic open-air market in the city centre, drawing local producers and artisans every weekend. Famous for its organic vegetables, smoked salmon, fresh flowers, and West of Ireland atmosphere.'),
  ('moycullen', 'Moycullen Farmers Market', 'Galway', 'Moycullen', 'Moycullen Village, Co. Galway', 53.3327, -9.1624, '{"Saturday"}'::TEXT[], '10:00am – 2:00pm', 'weekly', 'A friendly village market on the shores of Lough Corrib, showcasing the best of Connacht''s local food producers, crafts, and artisan goods.'),
  ('limerick_milk', 'Limerick Milk Market', 'Limerick', 'Limerick City', 'Cornmarket Row, Limerick City', 52.6635, -8.6274, '{"Friday","Saturday"}'::TEXT[], '8:00am – 3:00pm', 'weekly', 'One of Ireland''s oldest and most atmospheric markets, operating in its covered Victorian market building since 1852. Renowned for Limerick ham, local cheeses, and Munster produce.'),
  ('kenmare', 'Kenmare Farmers Market', 'Kerry', 'Kenmare', 'The Square, Kenmare, Co. Kerry', 51.8806, -9.5833, '{"Wednesday"}'::TEXT[], '10:00am – 1:00pm', 'weekly', 'A charming midweek market in the picturesque town of Kenmare, featuring local Kerry produce, artisan foods, organic vegetables, and handcrafted goods.'),
  ('killarney', 'Killarney Farmers Market', 'Kerry', 'Killarney', 'Market Cross, New Street, Killarney', 52.0574, -9.5052, '{"Friday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A lively Friday market in the gateway to the Ring of Kerry, celebrated for Kerry dairy products, organic meats, smoked fish, and seasonal mountain produce.'),
  ('ennis', 'Ennis Farmers Market', 'Clare', 'Ennis', 'Market Place, Ennis, Co. Clare', 52.8469, -8.9817, '{"Friday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'Clare''s most popular market, held every Friday in the historic town centre. A great source of Atlantic seafood, local cheeses, organic vegetables, and artisan breads from across the Burren region.'),
  ('waterford', 'Waterford Farmers Market', 'Waterford', 'Waterford City', 'Arundel Square, Waterford City', 52.2591, -7.1101, '{"Saturday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'The oldest city in Ireland hosts a wonderful Saturday market with fresh Waterford produce, artisan foods, local meats, and seasonal vegetables from the sunny South East.'),
  ('wexford', 'Wexford Farmers Market', 'Wexford', 'Wexford Town', 'Cornmarket, Wexford Town', 52.337, -6.4597, '{"Friday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A well-established Friday market in the heart of the Sunny South East, featuring Wexford strawberries in season, local vegetables, artisan dairy, and fresh catch from the Celtic Sea.'),
  ('kilkenny', 'Kilkenny Farmers Market', 'Kilkenny', 'Kilkenny City', 'The Parade, Kilkenny City', 52.6541, -7.2543, '{"Thursday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A vibrant Thursday market in the Medieval Mile, showcasing Kilkenny''s outstanding food heritage — artisan cheeses, organic meats, sourdough breads, and Nore Valley produce.'),
  ('bray', 'Bray Farmers Market', 'Wicklow', 'Bray', 'Main Street, Bray, Co. Wicklow', 53.201, -6.099, '{"Saturday"}'::TEXT[], '10:00am – 3:00pm', 'weekly', 'A popular seaside market on Bray''s main street, offering Wicklow Garden of Ireland produce, artisan baked goods, organic dairy, and local crafts.'),
  ('naas', 'Naas Farmers Market', 'Kildare', 'Naas', 'Town Centre, Naas, Co. Kildare', 53.2163, -6.66, '{"Sunday"}'::TEXT[], '10:00am – 3:00pm', 'weekly', 'Kildare''s premier Sunday market in the county town, drawing producers from across the Liffey Valley. Known for free-range eggs, artisan breads, heritage vegetables, and local honey.'),
  ('navan', 'Navan Farmers Market', 'Meath', 'Navan', 'Trimgate Street, Navan, Co. Meath', 53.6525, -6.6994, '{"Saturday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A Saturday market in the Royal County, showcasing the finest Boyne Valley produce — heritage potatoes, local beef, artisan cheeses, and seasonal fruit from Meath''s rich farmland.'),
  ('westport', 'Westport Country Market', 'Mayo', 'Westport', 'The Octagon, Westport, Co. Mayo', 53.7996, -9.5192, '{"Thursday"}'::TEXT[], '9:00am – 1:00pm', 'weekly', 'A charming Thursday market in one of Ireland''s tidiest towns, offering fresh Atlantic seafood, organic Connacht vegetables, handmade jams, artisan cheeses, and local craft goods.'),
  ('sligo', 'Sligo Farmers Market', 'Sligo', 'Sligo Town', 'JFK Parade, Sligo Town', 54.2762, -8.4761, '{"Saturday"}'::TEXT[], '9:30am – 2:00pm', 'weekly', 'A Saturday market in Yeats Country, featuring the finest produce from Sligo and North Connacht — wild Atlantic seafood, organic vegetables, artisan cheeses, and fresh flowers.'),
  ('letterkenny', 'Letterkenny Farmers Market', 'Donegal', 'Letterkenny', 'Main Street, Letterkenny, Co. Donegal', 54.9474, -7.7282, '{"Friday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'Donegal''s largest town hosts a wonderful Friday market celebrating the Wild Atlantic Way food culture — smoked salmon, lamb from Donegal hills, sea vegetables, and artisan baked goods.'),
  ('clonmel', 'Clonmel Farmers Market', 'Tipperary', 'Clonmel', 'O''Connell Street, Clonmel, Co. Tipperary', 52.3554, -7.7066, '{"Saturday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A Saturday market in the capital of Tipperary, the food county of Ireland. Renowned for Golden Vale dairy products, Tipperary beef, apple orchards produce, and artisan craft foods.'),
  ('athlone', 'Athlone Farmers Market', 'Westmeath', 'Athlone', 'Market Square, Athlone, Co. Westmeath', 53.4239, -7.9407, '{"Thursday"}'::TEXT[], '9:00am – 2:00pm', 'weekly', 'A Thursday market in the heart of Ireland, drawing producers from four provinces. The Shannon river town is known for its fresh lake fish, midlands beef, artisan dairy, and seasonal vegetables.'),
  ('carlow', 'Carlow Farmers Market', 'Carlow', 'Carlow Town', 'Potato Market, Carlow Town', 52.8376, -6.9333, '{"Saturday"}'::TEXT[], '9:00am – 1:00pm', 'weekly', 'A Saturday market in the heart of Ireland''s south-east, showcasing Barrow Valley produce, artisan foods, organic meats, local dairy, and handmade preserves from County Carlow.')
ON CONFLICT (id) DO NOTHING;

-- Producers
INSERT INTO producers (username, business_name, address, eircode, county, telephone, description, password_hash, joined_at)
VALUES
  ('admin', 'Admin Producer', 'Irish Grown HQ, Dublin', 'D01 F5P2', 'Dublin', '+353 1 000 0000', 'Platform administrator account.', 'scrypt:32768:8:1$VdnJYUmROCmKHSze$d664c355a1aae8fa660e84689d79f141f9c2d1cd61278e946af49d584c1978a1d05cd76a8f54fe541d28c5f0d6ee6c8aef124ffd7e92ec95e71331a8278311ef', '2026-01-01T00:00:00+00:00'::TIMESTAMPTZ),
  ('gordons_hill', 'Gordon''s Hill Farm', 'Gordonstown, Roscommon', 'F42 XY12', 'Roscommon', '+353 90 123 4567', 'A family-run farm in the heart of Roscommon, producing organic vegetables and free-range meat for three generations. We believe in farming in harmony with nature.', '', '2026-03-10T00:00:00+00:00'::TIMESTAMPTZ),
  ('ocallagh_farm', 'O''Callaghan Farm', 'Ballinagh, Co. Cavan', 'H12 AB34', 'Cavan', '+353 49 433 1234', 'Nestled in the rolling hills of Cavan, O''Callaghan Farm has produced free-range eggs and farmhouse dairy for over 30 years. Our hens roam freely on lush pasture year-round.', '', '2026-01-15T00:00:00+00:00'::TIMESTAMPTZ),
  ('martinbakery', 'Martin''s Organic Bakery', 'Midleton, Co. Cork', 'P25 CD56', 'Cork', '+353 21 461 7890', 'Martin''s crafts rustic sourdoughs and wholemeal loaves using stone-ground organic Irish rye and wheat. Every loaf is hand-shaped and slow-fermented for 24 hours.', '', '2026-02-03T00:00:00+00:00'::TIMESTAMPTZ),
  ('caheragh_farm', 'Caheragh Organic Farm', 'Caheragh, Skibbereen, Co. Cork', 'P81 EF78', 'Cork', '+353 28 412 3456', 'Set in the wild beauty of West Cork, Caheragh Organic Farm produces award-winning heather and blackberry honey. Our bees forage across unspoiled meadows and coastal hedgerows.', '', '2026-01-28T00:00:00+00:00'::TIMESTAMPTZ),
  ('connemara_creamery', 'Connemara Creamery', 'Clifden, Co. Galway', 'H71 GH90', 'Galway', '+353 95 21234', 'Our Atlantic coast creamery sources milk exclusively from grass-fed cows grazing on the Connemara landscape. We hand-churn butter, age artisan cheeses and make thick farmhouse yogurts.', '', '2026-02-20T00:00:00+00:00'::TIMESTAMPTZ),
  ('kavanagh_farm', 'Kavanagh''s Farm', 'Tinahely, Co. Wicklow', 'Y14 IJ12', 'Wicklow', '+353 402 38765', 'For four generations, Kavanagh''s have raised slow-grown lamb and beef on the bracken slopes of the Wicklow Mountains. All animals are reared outdoors with care and given space to thrive.', '', '2026-02-10T00:00:00+00:00'::TIMESTAMPTZ),
  ('mulroy_smokehouse', 'Mulroy Bay Smokehouse', 'Milford, Co. Donegal', 'F92 KL34', 'Donegal', '+353 74 915 3456', 'Perched on the shores of Mulroy Bay, we wild-catch Atlantic salmon and oak-smoke it over 24 hours using traditional methods. From bay to your door in under 48 hours.', '', '2026-03-01T00:00:00+00:00'::TIMESTAMPTZ),
  ('burren_botanicals', 'Burren Botanicals', 'Ballyvaughan, Co. Clare', 'V95 MN56', 'Clare', '+353 65 707 8901', 'From the limestone pavements of the Burren, we cold-press rapeseed oil and infuse it with freshly-grown herbs. Every bottle captures the unique terroir of this extraordinary landscape.', '', '2026-03-05T00:00:00+00:00'::TIMESTAMPTZ)
ON CONFLICT (username) DO NOTHING;

-- Producer categories
INSERT INTO producer_categories (producer_id, category)
SELECT p.id, v.category
FROM (VALUES
  ('admin', 'Vegetables & Greens'),
  ('admin', 'Dairy & Eggs'),
  ('admin', 'Baked Goods'),
  ('gordons_hill', 'Vegetables & Greens'),
  ('gordons_hill', 'Meat & Poultry'),
  ('ocallagh_farm', 'Eggs & Poultry'),
  ('ocallagh_farm', 'Dairy'),
  ('martinbakery', 'Artisan Baked'),
  ('martinbakery', 'Bread & Pastry'),
  ('caheragh_farm', 'Honey & Preserves'),
  ('caheragh_farm', 'Organic'),
  ('connemara_creamery', 'Dairy'),
  ('connemara_creamery', 'Cheese & Butter'),
  ('kavanagh_farm', 'Meat & Poultry'),
  ('kavanagh_farm', 'Free Range'),
  ('mulroy_smokehouse', 'Fish & Seafood'),
  ('mulroy_smokehouse', 'Smoked'),
  ('burren_botanicals', 'Herbs & Oils'),
  ('burren_botanicals', 'Organic')
) AS v(uname, category)
JOIN producers p ON p.username = v.uname
ON CONFLICT DO NOTHING;

-- Default producer settings
INSERT INTO producer_settings (producer_id)
SELECT id FROM producers
ON CONFLICT DO NOTHING;

-- Customers
INSERT INTO customers (username, display_name, email, password_hash, joined_at)
VALUES
  ('oskar', 'Oskar Bukolt', 'oskarbukolt@gmail.com', 'scrypt:32768:8:1$szNtEmx85mAYn8VS$9319dc3b2fe8959de6e98838ad6bc72bd5a2417469189713168ce497249b69f3ee994d986e8da54830a543dce13b0655f1b82db811e7b4ef7662f805ad748dd9', '2026-03-12T00:00:00+00:00'::TIMESTAMPTZ),
  ('admin', 'Admin User', 'admin@irishgrown.ie', 'scrypt:32768:8:1$VdnJYUmROCmKHSze$d664c355a1aae8fa660e84689d79f141f9c2d1cd61278e946af49d584c1978a1d05cd76a8f54fe541d28c5f0d6ee6c8aef124ffd7e92ec95e71331a8278311ef', '2026-01-01T00:00:00+00:00'::TIMESTAMPTZ)
ON CONFLICT (username) DO NOTHING;

-- Products
INSERT INTO products (producer_id, name, description, price, stock, category, image_path)
SELECT p.id, v.name, v.description, v.price, v.stock, v.category, v.image_path
FROM (VALUES
  ('ocallagh_farm', 'Farm Fresh Eggs', NULL, 4.5, 120, NULL, 'img/eggs.png'),
  ('martinbakery', 'Martin''s Organic Sourdough', NULL, 5.0, 35, NULL, 'sourdough.png'),
  ('caheragh_farm', 'Caheragh Organic Honey', NULL, 8.99, 75, NULL, 'honey.png'),
  ('martinbakery', 'Organic Rye Flour', NULL, 2.8, 250, NULL, 'flour.png'),
  ('gordons_hill', 'Organic Carrots', NULL, 1.8, 200, NULL, 'carrots.png'),
  ('gordons_hill', 'Organic Potatoes', NULL, 2.2, 500, NULL, 'potatoes.png'),
  ('gordons_hill', 'Organic Onions', NULL, 1.5, 300, NULL, 'onions.png'),
  ('gordons_hill', 'Organic Kale', NULL, 2.0, 50, NULL, 'kale.png'),
  ('gordons_hill', 'Organic Spinach', NULL, 2.1, 80, NULL, 'spinach.png'),
  ('gordons_hill', 'Organic Broccoli', NULL, 2.3, 60, NULL, 'broccoli.png'),
  ('gordons_hill', 'Organic Cauliflower', NULL, 2.5, 40, NULL, 'cauliflower.png'),
  ('gordons_hill', 'Organic Beetroot', NULL, 1.9, 90, NULL, 'beetroot.png'),
  ('gordons_hill', 'Organic Cabbage', NULL, 1.8, 70, NULL, 'cabbage.png'),
  ('gordons_hill', 'Organic Leeks', NULL, 2.0, 45, NULL, 'leeks.png'),
  ('gordons_hill', 'Organic Tomatoes', NULL, 2.4, 150, NULL, 'tomatoes.png'),
  ('gordons_hill', 'Organic Cucumber', NULL, 1.6, 100, NULL, 'cucumber.png'),
  ('gordons_hill', 'Organic Peppers', NULL, 2.2, 120, NULL, 'peppers.png'),
  ('gordons_hill', 'Organic Lettuce', NULL, 1.7, 80, NULL, 'lettuce.png'),
  ('gordons_hill', 'Organic Zucchini', NULL, 2.1, 60, NULL, 'zucchini.png'),
  ('gordons_hill', 'Organic Pumpkin', NULL, 3.5, 30, NULL, 'pumpkin.png'),
  ('burren_botanicals', 'Organic Apples', NULL, 3.8, 300, NULL, 'apples.png'),
  ('burren_botanicals', 'Organic Pears', NULL, 3.6, 200, NULL, 'pears.png'),
  ('ocallagh_farm', 'Organic Strawberries', NULL, 4.5, 100, NULL, 'strawberries.png'),
  ('ocallagh_farm', 'Organic Blueberries', NULL, 5.2, 80, NULL, 'blueberries.png'),
  ('ocallagh_farm', 'Organic Raspberries', NULL, 4.8, 60, NULL, 'raspberries.png'),
  ('connemara_creamery', 'Organic Milk', NULL, 1.8, 100, NULL, 'milk.png'),
  ('connemara_creamery', 'Organic Cheese', NULL, 7.5, 50, NULL, 'cheese.png'),
  ('connemara_creamery', 'Organic Yogurt', NULL, 2.8, 80, NULL, 'yogurt.png'),
  ('connemara_creamery', 'Organic Butter', NULL, 4.2, 120, NULL, 'butter.png'),
  ('kavanagh_farm', 'Organic Beef', NULL, 14.99, 40, NULL, 'beef.png'),
  ('kavanagh_farm', 'Organic Chicken', NULL, 9.99, 60, NULL, 'chicken.png'),
  ('kavanagh_farm', 'Organic Lamb', NULL, 12.99, 30, NULL, 'lamb.png'),
  ('kavanagh_farm', 'Organic Pork', NULL, 10.99, 50, NULL, 'pork.png'),
  ('mulroy_smokehouse', 'Donegal Smoked Salmon (200g)', 'Wild-caught Atlantic salmon, oak-smoked over 24 hours on the Donegal coast.', 11.99, 30, NULL, 'img/eggs.png'),
  ('mulroy_smokehouse', 'Oak-Smoked Mackerel Fillets', 'Fresh Atlantic mackerel, brined and cold-smoked over oak chips.', 7.5, 25, NULL, 'img/eggs.png'),
  ('connemara_creamery', 'Connemara Aged Cheddar', '12-month aged Irish cheddar with a sharp, nutty flavour.', 9.99, 20, NULL, 'img/eggs.png'),
  ('burren_botanicals', 'Burren Herb Rapeseed Oil (250ml)', 'Cold-pressed rapeseed oil infused with fresh rosemary and thyme from the Burren.', 6.99, 40, NULL, 'img/eggs.png'),
  ('caheragh_farm', 'Caheragh Blackberry Jam', 'Wild blackberry jam made with fruit hand-picked from Caheragh hedgerows.', 4.5, 35, NULL, 'img/blackberry_honey.png'),
  ('martinbakery', 'Martin''s Spelt Loaf', 'Stone-ground spelt sourdough with a crackly crust and open crumb.', 5.5, 18, NULL, 'img/wholemeal_bread.png')
) AS v(producer_username, name, description, price, stock, category, image_path)
JOIN producers p ON p.username = v.producer_username
ON CONFLICT DO NOTHING;

-- Orders (structured format; order_items use name snapshot with NULL product_id)
INSERT INTO orders (customer_id, delivery_first_name, delivery_last_name, delivery_email, delivery_phone, delivery_address, delivery_town, delivery_eircode, delivery_method, subtotal, delivery_fee, discount, total, coupon_code, status, placed_at)
SELECT c.id, 'Test', 'User', 'test@example.com', '0871234567', '1 Test St', 'Dublin', 'D01AB12', 'producer_delivery'::delivery_method_t, 9.0, 3.99, 0.0, 12.99, NULL, 'pending'::order_status_t, '2026-03-16T18:36:00+00:00'::TIMESTAMPTZ
FROM customers c WHERE c.username = 'oskar';

INSERT INTO orders (customer_id, delivery_first_name, delivery_last_name, delivery_email, delivery_phone, delivery_address, delivery_town, delivery_eircode, delivery_method, subtotal, delivery_fee, discount, total, coupon_code, status, placed_at)
SELECT c.id, 'Admin', 'User', 'admin@irishgrown.ie', '0861234567', '1 Test St', 'Dublin', 'D01AB12', 'producer_delivery'::delivery_method_t, 4.5, 3.99, 0.0, 8.49, NULL, 'pending'::order_status_t, '2026-03-16T18:41:00+00:00'::TIMESTAMPTZ
FROM customers c WHERE c.username = 'admin';

INSERT INTO orders (customer_id, delivery_first_name, delivery_last_name, delivery_email, delivery_phone, delivery_address, delivery_town, delivery_eircode, delivery_method, subtotal, delivery_fee, discount, total, coupon_code, status, placed_at)
SELECT c.id, 'Admin', 'User', 'admin@irishgrown.ie', '384798374987', NULL, NULL, NULL, 'collect_in_person'::delivery_method_t, 4.5, 0.0, 0.0, 4.5, NULL, 'pending'::order_status_t, '2026-03-18T21:15:00+00:00'::TIMESTAMPTZ
FROM customers c WHERE c.username = 'admin';

COMMIT;
