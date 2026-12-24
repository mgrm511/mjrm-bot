import asyncio
import random
import discord
from ai_engine import generate_trivia_ai
from config import MjrmTheme
from database import Database

# قفل القنوات لمنع تداخل لعبتين جماعيتين في نفس الروم
ACTIVE_CHANNELS: set[int] = set()

# طلبات الإيقاف لكل قناة
STOP_REQUESTS: set[int] = set()

# تتبع الأسئلة المستخدمة لمنع التكرار السريع
USED_MARATHON_IDS: set[int] = set()
USED_WHERE_IDS: set[int] = set()
USED_PHOTO_IDS: set[int] = set()

# بنك الماراثون (100 سؤال)
MARATHON_BANK = [
    {"category": "🌍 جغرافيا", "q": "ما هي الدولة التي تمتلك أكبر عدد من الجزر في العالم؟", "options": ["إندونيسيا", "السويد", "الفلبين", "اليابان"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "ما هو أطول نهر في قارة أفريقيا؟", "options": ["الكونغو", "النيجر", "النيل", "زامبيزي"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هي أصغر دولة في العالم من حيث المساحة؟", "options": ["موناكو", "الفاتيكان", "سان مارينو", "ليختنشتاين"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "أي مضيق يفصل آسيا عن أمريكا الشمالية؟", "options": ["جبل طارق", "هرمز", "بيرينغ", "ملقا"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هي عاصمة كندا الرسمية؟", "options": ["تورونتو", "أوتاوا", "مونتريال", "فانكوفر"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "في أي قارة تقع دولة تشيلي؟", "options": ["أمريكا الشمالية", "أمريكا الجنوبية", "أفريقيا", "أوروبا"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "ما هو أكبر محيط على وجه الأرض؟", "options": ["الأطلسي", "الهندي", "الهادئ", "المتجمد الشمالي"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هي عاصمة أستراليا؟", "options": ["سيدني", "ملبورن", "كانبرا", "بيرث"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هو البحر الذي لا يحتوي على ساحل بري (تحيط به التيارات فقط)؟", "options": ["البحر الميت", "بحر سارغاسو", "البحر الأحمر", "بحر قزوين"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "أي دولة تقع بين قارتي أوروبا وآسيا وتُعرف بجسر الحضارات؟", "options": ["اليونان", "تركيا", "إيطاليا", "إسبانيا"], "answer": 1},
    {"category": "🌍 جغرافيا", "q": "ما هي عاصمة البرازيل الرسمية؟", "options": ["ريو دي جانيرو", "ساو باولو", "برازيليا", "سلفادور"], "answer": 2},
    {"category": "🌍 جغرافيا", "q": "ما هو أعلى شلال في العالم؟", "options": ["نياغارا", "فيكتوريا", "آنجل", "إغوازو"], "answer": 2},
    {"category": "🏛️ تاريخ", "q": "في أي مدينة تقع مكتبة الإسكندرية التاريخية؟", "options": ["القاهرة", "الإسكندرية", "دمشق", "قرطاج"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "في أي عام هبط الإنسان لأول مرة على سطح القمر؟", "options": ["1965", "1969", "1972", "1975"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "من هو مؤسس علم الجبر؟", "options": ["ابن سينا", "الخوارزمي", "البيروني", "الكندي"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "ما هي الحضارة التي بنت مدينة ماتشو بيتشو؟", "options": ["المايا", "الأزتيك", "الإنكا", "الفراعنة"], "answer": 2},
    {"category": "🏛️ تاريخ", "q": "في أي عام انتهت الحرب العالمية الثانية؟", "options": ["1943", "1945", "1947", "1950"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "من هو الرحالة العربي الشهير صاحب كتاب «تحفة النظار»؟", "options": ["ابن خلدون", "ابن بطوطة", "المسعودي", "الإدريسي"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "في أي عام سقط جدار برلين؟", "options": ["1985", "1989", "1991", "1993"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "ما اسم السفينة الشهيرة التي غرقت عام 1912؟", "options": ["لوسيتانيا", "تايتانيك", "بريتانيك", "أولمبيك"], "answer": 1},
    {"category": "🏛️ تاريخ", "q": "من هو أول من بنى جامعة القرويين في فاس؟", "options": ["فاطمة الفهرية", "شجر الدر", "خولة بنت الأزور", "زبيدة بنت جعفر"], "answer": 0},
    {"category": "🏛️ تاريخ", "q": "ما هي عاصمة الدولة الأموية؟", "options": ["بغداد", "دمشق", "قرطبة", "القاهرة"], "answer": 1},
    {"category": "🔬 علوم", "q": "ما العنصر الكيميائي الذي رمزه Au؟", "options": ["الفضة", "الألمنيوم", "الذهب", "الأرجون"], "answer": 2},
    {"category": "🔬 علوم", "q": "ما الغاز الأكثر وفرة في الغلاف الجوي للأرض؟", "options": ["الأكسجين", "ثاني أكسيد الكربون", "النيتروجين", "الهيليوم"], "answer": 2},
    {"category": "🔬 علوم", "q": "كم عدد عظام جسم الإنسان البالغ تقريباً؟", "options": ["186", "206", "226", "246"], "answer": 1},
    {"category": "🔬 علوم", "q": "ما سرعة الضوء تقريباً في الفراغ؟", "options": ["150 ألف كم/ث", "300 ألف كم/ث", "500 ألف كم/ث", "30 ألف كم/ث"], "answer": 1},
    {"category": "🔬 علوم", "q": "ما هو أكبر عضو في جسم الإنسان؟", "options": ["الكبد", "الجلد", "الرئة", "القلب"], "answer": 1},
    {"category": "🔬 علوم", "q": "ما رمز العنصر الكيميائي للحديد؟", "options": ["Fe", "Ir", "Hi", "Hd"], "answer": 0},
    {"category": "🔬 علوم", "q": "أي فيتامين يُعرف بفيتامين أشعة الشمس؟", "options": ["A", "B12", "C", "D"], "answer": 3},
    {"category": "🔬 علوم", "q": "ما هو المعدن الوحيد السائل في درجة حرارة الغرفة؟", "options": ["الرصاص", "الزئبق", "الغاليوم", "الصوديوم"], "answer": 1},
    {"category": "🔬 علوم", "q": "كم عدد حجرات قلب الإنسان؟", "options": ["2", "3", "4", "6"], "answer": 2},
    {"category": "🔬 علوم", "q": "ما وحدة قياس شدة التيار الكهربائي؟", "options": ["الفولت", "الأمبير", "الأوم", "الواط"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم المحرك الرسومي الشهير من Epic Games؟", "options": ["Unity", "Unreal Engine", "Godot", "CryEngine"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "في أي لعبة ظهرت شخصية Master Chief؟", "options": ["Gears of War", "Halo", "Destiny", "Doom"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم الخريطة الكلاسيكية الأشهر في Counter-Strike؟", "options": ["Mirage", "Dust II", "Inferno", "Nuke"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما الشركة المطورة لسلسلة Zelda؟", "options": ["Sony", "Sega", "Nintendo", "Capcom"], "answer": 2},
    {"category": "🎮 ألعاب", "q": "في أي لعبة يوجد وحش يُسمى Creeper؟", "options": ["Roblox", "Minecraft", "Fortnite", "Terraria"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم البطل الرئيسي في سلسلة God of War؟", "options": ["دانتي", "كريتوس", "جيرالت", "أرثور"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "أي شركة طورت لعبة Elden Ring؟", "options": ["Ubisoft", "FromSoftware", "Activision", "EA"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم العملة الافتراضية داخل لعبة Fortnite؟", "options": ["Robux", "V-Bucks", "Minecoins", "CP"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "أي لعبة باتل رويال اشتهرت بعبارة Winner Winner Chicken Dinner؟", "options": ["Apex Legends", "PUBG", "Warzone", "Fortnite"], "answer": 1},
    {"category": "🎮 ألعاب", "q": "ما اسم الشخصية الرئيسية في سلسلة The Witcher؟", "options": ["جيرالت", "إيزيو", "سولد سنيك", "ناثان دريك"], "answer": 0},
    {"category": "💻 تقنية", "q": "ماذا تعني اختصاراً عبارة HTTP؟", "options": ["HyperText Transfer Protocol", "High Transfer Text Process", "Host Terminal Transfer Path", "Hyperlink Tool Protocol"], "answer": 0},
    {"category": "💻 تقنية", "q": "أي لغة برمجة تُعرف بشعار الثعبان؟", "options": ["Rust", "Python", "Go", "Swift"], "answer": 1},
    {"category": "💻 تقنية", "q": "ما قاعدة البيانات العلائقية الأشهر مفتوحة المصدر؟", "options": ["MongoDB", "Redis", "PostgreSQL", "Cassandra"], "answer": 2},
    {"category": "💻 تقنية", "q": "ما اختصار وحدة المعالجة المركزية في الحاسوب؟", "options": ["GPU", "RAM", "CPU", "SSD"], "answer": 2},
    {"category": "💻 تقنية", "q": "أي شركة تطور نظام التشغيل Android؟", "options": ["Apple", "Microsoft", "Google", "Meta"], "answer": 2},
    {"category": "💻 تقنية", "q": "كم بت (bit) في البايت الواحد (Byte)؟", "options": ["4", "8", "16", "32"], "answer": 1},
    {"category": "💻 تقنية", "q": "ما هي لغة تنسيق صفحات الويب المسؤولة عن الألوان والتصميم؟", "options": ["HTML", "CSS", "SQL", "PHP"], "answer": 1},
    {"category": "💻 تقنية", "q": "ما اسم النظام المستخدم لتتبع تعديلات الكود وإدارته؟", "options": ["Git", "Docker", "Nginx", "Figma"], "answer": 0},
    {"category": "💻 تقنية", "q": "أي شركة صنعت أول معالج تجاري i9؟", "options": ["AMD", "Intel", "Qualcomm", "ARM"], "answer": 1},
    {"category": "💻 تقنية", "q": "ماذا تعني RAM في أجهزة الحاسوب؟", "options": ["ذاكرة الوصول العشوائي", "ذاكرة القراءة فقط", "القرص الصلب", "بطاقة الشبكة"], "answer": 0},
    {"category": "🌌 فضاء", "q": "أي كوكب يُعرف بالكوكب الأحمر؟", "options": ["زحل", "المريخ", "عطارد", "الزهرة"], "answer": 1},
    {"category": "🌌 فضاء", "q": "كم يستغرق ضوء الشمس للوصول إلى الأرض تقريباً؟", "options": ["8 ثوانٍ", "8 دقائق", "8 ساعات", "8 أيام"], "answer": 1},
    {"category": "🌌 فضاء", "q": "ما اسم المجرة التي تقع فيها مجموعتنا الشمسية؟", "options": ["أندروميدا", "درب التبانة", "المثلث", "سحابة ماجلان"], "answer": 1},
    {"category": "🌌 فضاء", "q": "ما هو أقرب كوكب إلى الشمس؟", "options": ["الزهرة", "الأرض", "عطارد", "المريخ"], "answer": 2},
    {"category": "🌌 فضاء", "q": "ما هو أكبر كوكب في المجموعة الشمسية؟", "options": ["زحل", "المشتري", "نبتون", "أورانوس"], "answer": 1},
    {"category": "🌌 فضاء", "q": "أي كوكب يتميز بأكبر نظام حلقات مرئية؟", "options": ["المشتري", "زحل", "الزهرة", "المريخ"], "answer": 1},
    {"category": "🌌 فضاء", "q": "كم عدد كواكب المجموعة الشمسية المعترف بها حالياً؟", "options": ["7", "8", "9", "10"], "answer": 1},
    {"category": "🌌 فضاء", "q": "ما اسم التلسكوب الفضائي العملاق الذي أُطلق أواخر 2021؟", "options": ["هابل", "جيمس ويب", "كيبلر", "سبيتزر"], "answer": 1},
    {"category": "⚽ رياضة", "q": "أي منتخب فاز بكأس العالم 2022؟", "options": ["فرنسا", "البرازيل", "الأرجنتين", "ألمانيا"], "answer": 2},
    {"category": "⚽ رياضة", "q": "كم عدد لاعبي فريق كرة السلة داخل الملعب؟", "options": ["5", "6", "7", "8"], "answer": 0},
    {"category": "⚽ رياضة", "q": "كم مدة شوط واحد في مباراة كرة القدم؟", "options": ["30 دقيقة", "40 دقيقة", "45 دقيقة", "60 دقيقة"], "answer": 2},
    {"category": "⚽ رياضة", "q": "أي منتخب حقق أكثر عدد من بطولات كأس العالم لكرة القدم؟", "options": ["ألمانيا", "إيطاليا", "البرازيل", "الأرجنتين"], "answer": 2},
    {"category": "⚽ رياضة", "q": "في أي رياضة يُستخدم مصطلح «إيس» (Ace)؟", "options": ["الملاكمة", "التنس", "السباحة", "الجري"], "answer": 1},
    {"category": "⚽ رياضة", "q": "كم عدد حلقات الشعار الأولمبي؟", "options": ["4", "5", "6", "7"], "answer": 1},
    {"category": "⚽ رياضة", "q": "أي نادٍ إسباني يُعرف بلقب «الملكي»؟", "options": ["برشلونة", "ريال مدريد", "إشبيلية", "فالنسيا"], "answer": 1},
    {"category": "⚽ رياضة", "q": "كم متراً يبلغ طول سباق الماراثون تقريباً؟", "options": ["21 كم", "32 كم", "42 كم", "50 كم"], "answer": 2},
    {"category": "🎭 أدب وفنون", "q": "من مؤلف رواية «مئة عام من العزلة»؟", "options": ["بورخس", "غابرييل غارسيا ماركيز", "نيرودا", "إيزابيل الليندي"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "من رسم لوحة «ليلة النجوم»؟", "options": ["بيكاسو", "فان غوخ", "مونيه", "دافنشي"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "من رسم لوحة «الموناليزا»؟", "options": ["مايكل أنجلو", "ليوناردو دافنشي", "رافاييل", "رامبرانت"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "ما اسم مؤلف مسرحية «هاملت»؟", "options": ["شكسبير", "موليير", "غوته", "إبسن"], "answer": 0},
    {"category": "🎭 أدب وفنون", "q": "من هو مؤلف «ثلاثية القاهرة»؟", "options": ["طه حسين", "نجيب محفوظ", "توفيق الحكيم", "غسان كنفاني"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "ما هي الآلة الموسيقية التي تمتلك 88 مفتاحاً عادةً؟", "options": ["الغيتار", "البيانو", "الكمان", "الناي"], "answer": 1},
    {"category": "🎭 أدب وفنون", "q": "أي دولة اشتهرت بفن «الأوريغامي»؟", "options": ["الصين", "كوريا", "اليابان", "تايلاند"], "answer": 2},
    {"category": "🎭 أدب وفنون", "q": "من هو الشاعر العربي الملقب بأمير الشعراء؟", "options": ["المتنبي", "أحمد شوقي", "امرؤ القيس", "نزار قباني"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما عملة اليابان الرسمية؟", "options": ["الوون", "الين", "اليوان", "الدولار"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما عملة سويسرا الرسمية؟", "options": ["اليورو", "الفرنك السويسري", "الكرونة", "الجنيه"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما عملة المملكة المتحدة الرسمية؟", "options": ["اليورو", "الجنيه الإسترليني", "الفرنك", "الدولار"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما العملة الرسمية للمملكة العربية السعودية؟", "options": ["الدرهم", "الدينار", "الريال", "الليرة"], "answer": 2},
    {"category": "🌐 اقتصاد", "q": "ماذا يُطلق على ارتفاع الأسعار العام وتراجع القوة الشرائية؟", "options": ["الركود", "التضخم", "الاحتكار", "العجز"], "answer": 1},
    {"category": "🌐 اقتصاد", "q": "ما عملة كوريا الجنوبية الرسمية؟", "options": ["الين", "الوون", "اليوان", "البات"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "ما أسرع حيوان بري في العالم؟", "options": ["الأسد", "الفهد", "الغزال", "النمر"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "أي حيوان بحري يُعد الأذكى في اختبار المرآة؟", "options": ["القرش", "الدلفين", "قنديل البحر", "السلحفاة"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "ما هو أكبر حيوان على وجه الأرض حالياً؟", "options": ["الفيل الأفريقي", "الحوت الأزرق", "القرش الأبيض", "الزرافة"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "كم قلباً يمتلك الأخطبوط؟", "options": ["1", "2", "3", "4"], "answer": 2},
    {"category": "🦁 طبيعة", "q": "أي طائر لا يستطيع الطيران ولكنه أسرع طائر في الجري؟", "options": ["البطريق", "النعامة", "الكيوي", "الطاووس"], "answer": 1},
    {"category": "🦁 طبيعة", "q": "ما هو الحيوان الذي ينام وإحدى عينيه مفتوحة؟", "options": ["الأسد", "الدلفين", "القرد", "الدب"], "answer": 1},
    {"category": "📚 لغة عربية", "q": "كم عدد حروف اللغة العربية؟", "options": ["26", "27", "28", "29"], "answer": 2},
    {"category": "📚 لغة عربية", "q": "ما جمع كلمة «عنكبوت»؟", "options": ["عناكب", "عنكبوتات", "عناكيب", "جميعها صحيحة"], "answer": 0},
    {"category": "📚 لغة عربية", "q": "ما ضد كلمة «الصدق»؟", "options": ["الوعد", "الكذب", "الأمانة", "العدل"], "answer": 1},
    {"category": "📚 لغة عربية", "q": "ما هو مثنى كلمة «عصا»؟", "options": ["عصيان", "عصوان", "عصاتان", "عصوين"], "answer": 1},
    {"category": "📚 لغة عربية", "q": "ماذا تُسمى اللغة العربية؟", "options": ["لغة القاف", "لغة الضاد", "لغة النون", "لغة الصاد"], "answer": 1},
    {"category": "📚 لغة عربية", "q": "ما جمع كلمة «حليب»؟", "options": ["أحلبة", "حلائب", "لا جمع لها (اسم جنس)", "حلوب"], "answer": 2},
    {"category": "🧠 ألغاز", "q": "ما العدد الأولي الوحيد الزوجي؟", "options": ["0", "1", "2", "4"], "answer": 2},
    {"category": "🧠 ألغاز", "q": "ما ناتج 15 × 4؟", "options": ["45", "50", "60", "75"], "answer": 2},
    {"category": "🧠 ألغاز", "q": "ما هو الشيء الذي يزداد كلما أخذت منه؟", "options": ["الوقت", "الحفرة", "المال", "الظل"], "answer": 1},
    {"category": "🧠 ألغاز", "q": "ما هو الشيء الذي تذبحه وتبكي عليه؟", "options": ["الثوم", "البصل", "الفلفل", "الليمون"], "answer": 1},
    {"category": "🧠 ألغاز", "q": "إذا كان اليوم الثلاثاء، فبعد 7 أيام يكون؟", "options": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس"], "answer": 1},
    {"category": "🧠 ألغاز", "q": "ما ناتج (9 × 9) − 11؟", "options": ["60", "70", "80", "90"], "answer": 1},
]

# بنك الأماكن والمناطق (50 مكاناً ومنطقة: 20 بصور مباشرة مضمونة + 30 بتلميحات متدرجة)
WHERE_IS_BANK = [
    {"clues": ["تلميح 1: معلم صخري وردي منحوت في الجبال.", "تلميح 2: يقع في الأردن."], "answers": ["الاردن", "الأردن", "jordan", "البتراء"], "display": "البتراء — الأردن", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e5/Al_Khazneh_Petra_edit_2.jpg/960px-Al_Khazneh_Petra_edit_2.jpg"},
    {"clues": ["تلميح 1: قنوات مائية وقوارب جندول تاريخية.", "تلميح 2: يقع في إيطاليا."], "answers": ["البندقية", "فينيسيا", "venice", "إيطاليا", "ايطاليا"], "display": "البندقية — إيطاليا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/df/Santa_Maria_della_Salute_%282%29.jpg/960px-Santa_Maria_della_Salute_%282%29.jpg"},
    {"clues": ["تلميح 1: برج حديدي شهير في باريس.", "تلميح 2: يقع في فرنسا."], "answers": ["برج ايفل", "برج إيفل", "ايفل", "eiffel", "فرنسا", "باريس"], "display": "برج إيفل — فرنسا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/85/Tour_Eiffel_Wikimedia_Commons_%28cropped%29.jpg/800px-Tour_Eiffel_Wikimedia_Commons_%28cropped%29.jpg"},
    {"clues": ["تلميح 1: بوابات توري حمراء متتالية.", "تلميح 2: يقع في اليابان."], "answers": ["كيوتو", "kyoto", "اليابان", "japan"], "display": "كيوتو — اليابان", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e0/Fushimi_Inari_Taisha_Torii_gates.jpg/960px-Fushimi_Inari_Taisha_Torii_gates.jpg"},
    {"clues": ["تلميح 1: مدرج روماني قديم في روما.", "تلميح 2: يقع في إيطاليا."], "answers": ["الكولوسيوم", "colosseum", "روما", "إيطاليا", "ايطاليا"], "display": "الكولوسيوم — إيطاليا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/de/Colosseo_2020.jpg/960px-Colosseo_2020.jpg"},
    {"clues": ["تلميح 1: مدينة أثرية فوق جبال الأنديز.", "تلميح 2: تقع في بيرو."], "answers": ["ماتشو بيتشو", "machu picchu", "البيرو", "بيرو", "peru"], "display": "ماتشو بيتشو — بيرو", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/eb/Machu_Picchu%2C_Peru.jpg/960px-Machu_Picchu%2C_Peru.jpg"},
    {"clues": ["تلميح 1: جسر معلق برتقالي في سان فرانسيسكو.", "تلميح 2: يقع في الولايات المتحدة."], "answers": ["جولدن جيت", "golden gate", "سان فرانسيسكو", "امريكا", "أمريكا", "usa"], "display": "جسر البوابة الذهبية — الولايات المتحدة", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0c/GoldenGateBridge-001.jpg/960px-GoldenGateBridge-001.jpg"},
    {"clues": ["تلميح 1: أعلى قمة جبلية على وجه الأرض.", "تلميح 2: تقع بين نيبال والصين."], "answers": ["ايفرست", "إيفرست", "everest", "نيبال", "الصين"], "display": "قمة إيفرست — نيبال/الصين", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d1/Mount_Everest_as_seen_from_Drukair2_PLW_edit.jpg/960px-Mount_Everest_as_seen_from_Drukair2_PLW_edit.jpg"},
    {"clues": ["تلميح 1: مجمع تاريخي إسلامي بقصر الحمراء.", "تلميح 2: يقع في إسبانيا."], "answers": ["غرناطة", "granada", "اسبانيا", "إسبانيا", "spain"], "display": "قصر الحمراء — إسبانيا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/de/Dawn_Charles_V_Palace_Alhambra_Granada_Andalusia_Spain.jpg/960px-Dawn_Charles_V_Palace_Alhambra_Granada_Andalusia_Spain.jpg"},
    {"clues": ["تلميح 1: شلالات مائية ضخمة على الحدود.", "تلميح 2: تقع بين كندا والولايات المتحدة."], "answers": ["نياجارا", "نياغارا", "niagara", "كندا", "canada"], "display": "شلالات نياغارا — كندا/أمريكا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/3Falls_Niagara.jpg/960px-3Falls_Niagara.jpg"},
    {"clues": ["تلميح 1: برج رخامي مائل شهير.", "تلميح 2: يقع في إيطاليا."], "answers": ["بيزا", "برج بيزا", "pisa", "إيطاليا", "ايطاليا"], "display": "برج بيزا المائل — إيطاليا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/66/The_Leaning_Tower_of_Pisa_SB.jpeg/800px-The_Leaning_Tower_of_Pisa_SB.jpeg"},
    {"clues": ["تلميح 1: ضريح رخامي أبيض في أغرا.", "تلميح 2: يقع في الهند."], "answers": ["تاج محل", "taj mahal", "الهند", "india"], "display": "تاج محل — الهند", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/da/Taj-Mahal.jpg/960px-Taj-Mahal.jpg"},
    {"clues": ["تلميح 1: تمثال ضخم في ميناء نيويورك.", "تلميح 2: يقع في الولايات المتحدة."], "answers": ["تمثال الحرية", "statue of liberty", "نيويورك", "امريكا", "أمريكا", "usa"], "display": "تمثال الحرية — الولايات المتحدة", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a1/Statue_of_Liberty_7.jpg/800px-Statue_of_Liberty_7.jpg"},
    {"clues": ["تلميح 1: أطول ناطحة سحاب في العالم.", "تلميح 2: تقع في دبي بالإمارات."], "answers": ["برج خليفة", "burj khalifa", "دبي", "الامارات", "الإمارات", "uae"], "display": "برج خليفة — الإمارات", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/93/Burj_Khalifa.jpg/600px-Burj_Khalifa.jpg"},
    {"clues": ["تلميح 1: مبنى بأشرعة بيضاء على الميناء.", "تلميح 2: يقع في أستراليا."], "answers": ["سيدني", "اوبرا سيدني", "أوبرا سيدني", "sydney", "استراليا", "أستراليا", "australia"], "display": "أوبرا سيدني — أستراليا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/40/Sydney_Opera_House_Sails.jpg/960px-Sydney_Opera_House_Sails.jpg"},
    {"clues": ["تلميح 1: برج ساعة شهير في لندن.", "تلميح 2: يقع في المملكة المتحدة."], "answers": ["بيغ بن", "بغ بن", "big ben", "لندن", "بريطانيا", "uk"], "display": "بيغ بن — المملكة المتحدة", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/93/Clock_Tower_-_Palace_of_Westminster%2C_London_-_May_2007.jpg/640px-Clock_Tower_-_Palace_of_Westminster%2C_London_-_May_2007.jpg"},
    {"clues": ["تلميح 1: سور دفاعي تاريخي طويل جداً.", "تلميح 2: يقع في الصين."], "answers": ["سور الصين", "سور الصين العظيم", "الصين", "great wall", "china"], "display": "سور الصين العظيم — الصين", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/23/The_Great_Wall_of_China_at_Jinshanling-edit.jpg/960px-The_Great_Wall_of_China_at_Jinshanling-edit.jpg"},
    {"clues": ["تلميح 1: أهرامات فرعونية في الجيزة.", "تلميح 2: تقع في مصر."], "answers": ["مصر", "الاهرامات", "الأهرامات", "الجيزة", "egypt"], "display": "أهرامات الجيزة — مصر", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/af/All_Gizah_Pyramids.jpg/960px-All_Gizah_Pyramids.jpg"},
    {"clues": ["تلميح 1: منازل بيضاء وقباب زرقاء على البحر.", "تلميح 2: تقع في اليونان."], "answers": ["سانتوريني", "santorini", "اليونان", "greece"], "display": "سانتوريني — اليونان", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/82/Oia%2C_Santorini_HDR_sunset.jpg/960px-Oia%2C_Santorini_HDR_sunset.jpg"},
    {"clues": ["تلميح 1: صرح تاريخي بقبة ضخمة في إسطنبول.", "تلميح 2: يقع في تركيا."], "answers": ["ايا صوفيا", "آيا صوفيا", "تركيا", "اسطنبول", "إسطنبول", "turkey"], "display": "آيا صوفيا — تركيا", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/22/Hagia_Sophia_Mars_2013.jpg/960px-Hagia_Sophia_Mars_2013.jpg"},
    {"clues": ["تلميح 1: مدينة تاريخية في السعودية تشتهر بمدائن صالح (الحِجر).", "تلميح 2: تقع في منطقة المدينة المنورة شمال غرب المملكة."], "answers": ["العلا", "مدائن صالح", "الحجر", "السعودية"], "display": "العُلا / الحِجر — السعودية", "image_url": None},
    {"clues": ["تلميح 1: حي تاريخي عريق في الرياض يُعد مهد الدولة السعودية الأولى.", "تلميح 2: يضم حي الطريف المسجل في اليونسكو."], "answers": ["الدرعية", "الطريف", "الرياض", "السعودية"], "display": "الدرعية التاريخية — السعودية", "image_url": None},
    {"clues": ["تلميح 1: منطقة خضراء ومرتفعات ضبابية باردة جنوب السعودية.", "تلميح 2: تشتهر بالسودة وتلفريك الجبال."], "answers": ["أبها", "ابها", "عسير", "السودة", "السعودية"], "display": "أبها / السودة — السعودية", "image_url": None},
    {"clues": ["تلميح 1: مسجد أبيض ضخم يُعد من أكبر المساجد في العالم.", "تلميح 2: يقع في أبوظبي بالإمارات."], "answers": ["الشيخ زايد", "جامع الشيخ زايد", "ابوظبي", "أبوظبي", "الامارات", "الإمارات"], "display": "جامع الشيخ زايد — الإمارات", "image_url": None},
    {"clues": ["تلميح 1: جزيرة في الخليج العربي تشتهر بمبانيها التراثية واللؤلؤ.", "تلميح 2: ترتبط بجسر الملك فهد مع السعودية."], "answers": ["البحرين", "المحرق", "المنامة", "bahrain"], "display": "المحرق / المنامة — البحرين", "image_url": None},
    {"clues": ["تلميح 1: مدينة ساحلية في قطر تشتهر بسوق واقف ومتحف الفن الإسلامي.", "تلميح 2: عاصمة قطر."], "answers": ["الدوحة", "قطر", "doha", "qatar"], "display": "الدوحة — قطر", "image_url": None},
    {"clues": ["تلميح 1: أبراج مائية خرسانية شهيرة بتصميم كروي أزرق على الخليج.", "تلميح 2: تقع في الكويت."], "answers": ["ابراج الكويت", "أبراج الكويت", "الكويت", "kuwait"], "display": "أبراج الكويت — الكويت", "image_url": None},
    {"clues": ["تلميح 1: جبل ومحمية طبيعية في عُمان تشتهر بالمدرجات والورود.", "تلميح 2: يُعرف بالجبل الأخضر."], "answers": ["الجبل الاخضر", "الجبل الأخضر", "عمان", "عُمان", "oman"], "display": "الجبل الأخضر — عُمان", "image_url": None},
    {"clues": ["تلميح 1: قلعة أثرية شامخة على تلة وسط العاصمة الأردنية.", "تلميح 2: تقع في عمّان."], "answers": ["قلعة عمان", "جبل القلعة", "عمان", "الاردن", "الأردن"], "display": "جبل القلعة — الأردن", "image_url": None},
    {"clues": ["تلميح 1: مدينة مغربية جبلية تُلقب بـ «المدينة الزرقاء».", "تلميح 2: تقع في شمال المغرب بجبال الريف."], "answers": ["شفشاون", "المغرب", "chefchaouen", "morocco"], "display": "شفشاون — المغرب", "image_url": None},
    {"clues": ["تلميح 1: مدرج روماني عظيم في تونس يُعد ثالث أكبر مدرج في العالم.", "تلميح 2: يقع في مدينة الجم."], "answers": ["الجم", "قصر الجم", "تونس", "tunisia"], "display": "مدرج الجم — تونس", "image_url": None},
    {"clues": ["تلميح 1: صحراء شاسعة وتكوينات صخرية في جنوب الجزائر.", "تلميح 2: تشتهر بمنطقة تاسيلي ناجر."], "answers": ["تاسيلي", "تمنراست", "الجزائر", "algeria"], "display": "تاسيلي ناجر — الجزائر", "image_url": None},
    {"clues": ["تلميح 1: معبد فرعوني ضخم منحوت في الصخر جنوب مصر.", "تلميح 2: يقع بالقرب من أسوان وبحيرة ناصر."], "answers": ["ابو سمبل", "أبو سمبل", "اسوان", "أسوان", "مصر"], "display": "معبد أبو سمبل — مصر", "image_url": None},
    {"clues": ["تلميح 1: مدينة أثرية لبنانية تضم معبد جوبيتر وأعمدة ضخمة.", "تلميح 2: تقع في سهل البقاع."], "answers": ["بعلبك", "لبنان", "baalbek", "lebanon"], "display": "قلعة بعلبك — لبنان", "image_url": None},
    {"clues": ["تلميح 1: منطقة طبيعية خلابة في تركيا تشتهر بالمناطيد الحرارية فجراً.", "تلميح 2: تقع وسط الأناضول."], "answers": ["كابادوكيا", "كبادوكيا", "تركيا", "cappadocia", "turkey"], "display": "كابادوكيا — تركيا", "image_url": None},
    {"clues": ["تلميح 1: معلم إغريقي قديم يعتلي هضبة وسط العاصمة أثينا.", "تلميح 2: يضم معبد البارثينون."], "answers": ["الاكروبوليس", "الأكروبوليس", "البارثينون", "اثينا", "أثينا", "اليونان"], "display": "الأكروبوليس — اليونان", "image_url": None},
    {"clues": ["تلميح 1: قصر خيالي فوق قمة جبلية في بافاريا ألهم قصص ديزني.", "تلميح 2: يقع في ألمانيا."], "answers": ["نويشفانشتاين", "المانيا", "ألمانيا", "بافاريا", "germany"], "display": "قلعة نويشفانشتاين — ألمانيا", "image_url": None},
    {"clues": ["تلميح 1: قمة جبلية هرمية شهيرة مغطاة بالثلوج في جبال الألب.", "تلميح 2: تقع في سويسرا."], "answers": ["ماترهورن", "زيرمات", "سويسرا", "switzerland", "matterhorn"], "display": "جبل ماترهورن — سويسرا", "image_url": None},
    {"clues": ["تلميح 1: قوس نصر حجري عملاق يتوسط شارع الشانزليزيه.", "تلميح 2: يقع في باريس بفرنسا."], "answers": ["قوس النصر", "الشانزليزيه", "باريس", "فرنسا"], "display": "قوس النصر — فرنسا", "image_url": None},
    {"clues": ["تلميح 1: متحف شهير يضم لوحة الموناليزا وهرماً زجاجياً.", "تلميح 2: يقع في باريس."], "answers": ["اللوفر", "متحف اللوفر", "louvre", "فرنسا", "باريس"], "display": "متحف اللوفر — فرنسا", "image_url": None},
    {"clues": ["تلميح 1: كاتدرائية ضخمة غير مكتملة بتصميم معماري فريد في برشلونة.", "تلميح 2: صممها أنطوني غاودي في إسبانيا."], "answers": ["ساغرادا فاميليا", "برشلونة", "اسبانيا", "إسبانيا"], "display": "ساغرادا فاميليا — إسبانيا", "image_url": None},
    {"clues": ["تلميح 1: بحيرة زرقاء فيروزية وسط غابات وجبال متدرجة بالشلالات.", "تلميح 2: تقع في كرواتيا."], "answers": ["بليتفيتش", "كرواتيا", "plitvice", "croatia"], "display": "بحيرات بليتفيتش — كرواتيا", "image_url": None},
    {"clues": ["تلميح 1: قرى صيد ملونة مبنية على منحدرات صخرية تطل على البحر.", "تلميح 2: تقع في إيطاليا."], "answers": ["تشينكوي تيري", "ايطاليا", "إيطاليا", "cinque terre"], "display": "تشينكوي تيري — إيطاليا", "image_url": None},
    {"clues": ["تلميح 1: برج يلتصق به سحاب وناطحة سحاب توأم بجسر معلق.", "تلميح 2: يقع في كوالالمبور بماليزيا."], "answers": ["بتروناس", "ابراج بتروناس", "كوالالمبور", "ماليزيا", "malaysia"], "display": "أبراج بتروناس — ماليزيا", "image_url": None},
    {"clues": ["تلميح 1: جبل بركاني متناسق القمة ومغطى بالثلوج قرب طوكيو.", "تلميح 2: يُعد رمزاً طبيعياً لليابان."], "answers": ["فوجي", "جبل فوجي", "اليابان", "fuji", "japan"], "display": "جبل فوجي — اليابان", "image_url": None},
    {"clues": ["تلميح 1: قصر ومنتجع ضخم على شكل قارب فوق 3 أبراج في سنغافورة.", "تلميح 2: يُعرف بمارينا باي ساندز."], "answers": ["مارينا باي", "سنغافورة", "singapore"], "display": "مارينا باي ساندز — سنغافورة", "image_url": None},
    {"clues": ["تلميح 1: تمثال ضخم يقف بذراعين ممدودتين فوق جبل كوركوفادو.", "تلميح 2: يطل على ريو دي جانيرو بالبرازيل."], "answers": ["البرازيل", "ريو", "ريو دي جانيرو", "brazil"], "display": "تمثال ريو دي جانيرو — البرازيل", "image_url": None},
    {"clues": ["تلميح 1: أخدود صخري أحمر عميق نحته نهر كولورادو.", "تلميح 2: يقع في ولاية أريزونا بأمريكا."], "answers": ["جراند كانيون", "الاخدود العظيم", "امريكا", "أمريكا", "arizona"], "display": "جراند كانيون — الولايات المتحدة", "image_url": None},
    {"clues": ["تلميح 1: بحيرة زمردية محاطة بجبال الروكي في كندا.", "تلميح 2: تُعد أشهر معلم في حديقة بانف."], "answers": ["بانف", "لويز", "بحيرة لويز", "كندا", "canada"], "display": "بحيرة لويز / بانف — كندا", "image_url": None},
    {"clues": ["تلميح 1: مسطح ملحي أبيض ضخم يتحول إلى مرآة عملاقة عند نزول المطر.", "تلميح 2: يقع في بوليفيا."], "answers": ["اويوني", "أويوني", "بوليفيا", "uyuni", "bolivia"], "display": "سالار دي أويوني — بوليفيا", "image_url": None},
]

# قائمة أعلام متنوعة (خالية تماماً من إسرائيل)
_FLAGS_DATA = [
    ("sa", "السعودية", ["السعودية", "المملكة العربية السعودية", "saudi"]),
    ("ae", "الإمارات", ["الامارات", "الإمارات", "uae"]),
    ("eg", "مصر", ["مصر", "egypt"]),
    ("jo", "الأردن", ["الاردن", "الأردن", "jordan"]),
    ("ma", "المغرب", ["المغرب", "morocco"]),
    ("dz", "الجزائر", ["الجزائر", "algeria"]),
    ("tn", "تونس", ["تونس", "tunisia"]),
    ("iq", "العراق", ["العراق", "iraq"]),
    ("kw", "الكويت", ["الكويت", "kuwait"]),
    ("qa", "قطر", ["قطر", "qatar"]),
    ("bh", "البحرين", ["البحرين", "bahrain"]),
    ("om", "عُمان", ["عمان", "عُمان", "oman"]),
    ("lb", "لبنان", ["لبنان", "lebanon"]),
    ("sy", "سوريا", ["سوريا", "syria"]),
    ("ps", "فلسطين", ["فلسطين", "palestine"]),
    ("ye", "اليمن", ["اليمن", "yemen"]),
    ("sd", "السودان", ["السودان", "sudan"]),
    ("ly", "ليبيا", ["ليبيا", "libya"]),
    ("mr", "موريتانيا", ["موريتانيا", "mauritania"]),
    ("so", "الصومال", ["الصومال", "somalia"]),
    ("dj", "جيبوتي", ["جيبوتي", "djibouti"]),
    ("km", "جزر القمر", ["جزر القمر", "القمر", "comoros"]),
    ("jp", "اليابان", ["اليابان", "japan"]),
    ("kr", "كوريا الجنوبية", ["كوريا الجنوبية", "كوريا", "south korea"]),
    ("kp", "كوريا الشمالية", ["كوريا الشمالية", "north korea"]),
    ("cn", "الصين", ["الصين", "china"]),
    ("in", "الهند", ["الهند", "india"]),
    ("pk", "باكستان", ["باكستان", "pakistan"]),
    ("id", "إندونيسيا", ["اندونيسيا", "إندونيسيا", "indonesia"]),
    ("my", "ماليزيا", ["ماليزيا", "malaysia"]),
    ("th", "تايلاند", ["تايلاند", "thailand"]),
    ("vn", "فيتنام", ["فيتنام", "vietnam"]),
    ("ph", "الفلبين", ["الفلبين", "philippines"]),
    ("tr", "تركيا", ["تركيا", "turkey"]),
    ("ir", "إيران", ["ايران", "إيران", "iran"]),
    ("af", "أفغانستان", ["افغانستان", "أفغانستان", "afghanistan"]),
    ("bd", "بنغلاديش", ["بنغلاديش", "bangladesh"]),
    ("lk", "سريلانكا", ["سريلانكا", "sri lanka"]),
    ("np", "نيبال", ["نيبال", "nepal"]),
    ("kz", "كازاخستان", ["كازاخستان", "kazakhstan"]),
    ("uz", "أوزبكستان", ["اوزبكستان", "أوزبكستان", "uzbekistan"]),
    ("sg", "سنغافورة", ["سنغافورة", "singapore"]),
    ("us", "الولايات المتحدة", ["امريكا", "أمريكا", "الولايات المتحدة", "usa"]),
    ("ca", "كندا", ["كندا", "canada"]),
    ("mx", "المكسيك", ["المكسيك", "mexico"]),
    ("br", "البرازيل", ["البرازيل", "brazil"]),
    ("ar", "الأرجنتين", ["الارجنتين", "الأرجنتين", "argentina"]),
    ("cl", "تشيلي", ["تشيلي", "chile"]),
    ("co", "كولومبيا", ["كولومبيا", "colombia"]),
    ("pe", "بيرو", ["بيرو", "البيرو", "peru"]),
    ("uy", "أوروغواي", ["اوروغواي", "أوروغواي", "uruguay"]),
    ("ve", "فنزويلا", ["فنزويلا", "venezuela"]),
    ("cu", "كوبا", ["كوبا", "cuba"]),
    ("jm", "جامايكا", ["جامايكا", "jamaica"]),
    ("gb", "المملكة المتحدة", ["بريطانيا", "المملكة المتحدة", "انجلترا", "uk"]),
    ("fr", "فرنسا", ["فرنسا", "france"]),
    ("de", "ألمانيا", ["المانيا", "ألمانيا", "germany"]),
    ("it", "إيطاليا", ["ايطاليا", "إيطاليا", "italy"]),
    ("es", "إسبانيا", ["اسبانيا", "إسبانيا", "spain"]),
    ("pt", "البرتغال", ["البرتغال", "portugal"]),
    ("nl", "هولندا", ["هولندا", "netherlands"]),
    ("be", "بلجيكا", ["بلجيكا", "belgium"]),
    ("ch", "سويسرا", ["سويسرا", "switzerland"]),
    ("at", "النمسا", ["النمسا", "austria"]),
    ("se", "السويد", ["السويد", "sweden"]),
    ("no", "النرويج", ["النرويج", "norway"]),
    ("dk", "الدنمارك", ["الدنمارك", "denmark"]),
    ("fi", "فنلندا", ["فنلندا", "finland"]),
    ("pl", "بولندا", ["بولندا", "poland"]),
    ("ua", "أوكرانيا", ["اوكرانيا", "أوكرانيا", "ukraine"]),
    ("ru", "روسيا", ["روسيا", "russia"]),
    ("gr", "اليونان", ["اليونان", "greece"]),
    ("ro", "رومانيا", ["رومانيا", "romania"]),
    ("hu", "المجر", ["المجر", "hungary"]),
    ("cz", "التشيك", ["التشيك", "czech"]),
    ("ie", "أيرلندا", ["ايرلندا", "أيرلندا", "ireland"]),
    ("is", "آيسلندا", ["ايسلندا", "آيسلندا", "iceland"]),
    ("hr", "كرواتيا", ["كرواتيا", "croatia"]),
    ("rs", "صربيا", ["صربيا", "serbia"]),
    ("za", "جنوب أفريقيا", ["جنوب افريقيا", "جنوب أفريقيا", "south africa"]),
    ("ng", "نيجيريا", ["نيجيريا", "nigeria"]),
    ("ke", "كينيا", ["كينيا", "kenya"]),
    ("et", "إثيوبيا", ["اثيوبيا", "إثيوبيا", "ethiopia"]),
    ("gh", "غانا", ["غانا", "ghana"]),
    ("sn", "السنغال", ["السنغال", "senegal"]),
    ("tz", "تنزانيا", ["تنزانيا", "tanzania"]),
    ("au", "أستراليا", ["استراليا", "أستراليا", "australia"]),
]

# بنك الصور والتخمين (100 عنصر: أماكن عامة مصورة + ظواهر/فضاء + أعلام)
_PLACES_FOR_PHOTO: list[dict] = [
    {
        "title": "🏛️ أين يقع هذا المكان؟",
        "hint": "اكتب اسم المكان أو الدولة في الشات!",
        "answers": p["answers"],
        "display": p["display"],
        "image_url": p["image_url"],
    }
    for p in WHERE_IS_BANK
    if p.get("image_url")
]

_PHENOMENA_FOR_PHOTO: list[dict] = [
    {"title": "🌌 ظاهرة طبيعية", "hint": "ما اسم هذه الظاهرة الضوئية؟", "answers": ["الشفق القطبي", "الاورورا", "الأورورا", "aurora"], "display": "الشفق القطبي (Aurora)", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/aa/Polarlicht_2.jpg/960px-Polarlicht_2.jpg"},
    {"title": "🪐 فضاء", "hint": "ما اسم هذا الكوكب؟", "answers": ["زحل", "saturn"], "display": "كوكب زحل", "image_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c7/Saturn_during_Equinox.jpg/960px-Saturn_during_Equinox.jpg"},
]

_FLAGS_FOR_PHOTO: list[dict] = [
    {
        "title": "🚩 تخمين العلم",
        "hint": "علم أي دولة هذا؟",
        "answers": answers,
        "display": name,
        "image_url": f"https://flagcdn.com/w640/{code}.png",
    }
    for code, name, answers in _FLAGS_DATA
]

PHOTO_QUIZ_BANK: list[dict] = (
    _PLACES_FOR_PHOTO
    + _PHENOMENA_FOR_PHOTO
    + _FLAGS_FOR_PHOTO[: max(0, 100 - len(_PLACES_FOR_PHOTO) - len(_PHENOMENA_FOR_PHOTO))]
)


def stop_channel_game(channel_id: int) -> bool:
    if channel_id not in ACTIVE_CHANNELS:
        return False
    STOP_REQUESTS.add(channel_id)
    return True


class ChannelGuard:
    def __init__(self, channel_id: int):
        self.channel_id = channel_id
        self.acquired = False

    def __enter__(self):
        if self.channel_id in ACTIVE_CHANNELS:
            return False
        ACTIVE_CHANNELS.add(self.channel_id)
        STOP_REQUESTS.discard(self.channel_id)
        self.acquired = True
        return True

    def __exit__(self, exc_type, exc_val, exc_tb):
        STOP_REQUESTS.discard(self.channel_id)
        if self.acquired:
            ACTIVE_CHANNELS.discard(self.channel_id)


def _pick_non_repeating(bank: list[dict], used_ids: set[int], count: int) -> list[dict]:
    available = [i for i in range(len(bank)) if i not in used_ids]
    if len(available) < count:
        used_ids.clear()
        available = list(range(len(bank)))
    chosen_idx = random.sample(available, k=min(count, len(available)))
    used_ids.update(chosen_idx)
    return [bank[i] for i in chosen_idx]


class MarathonRoundView(discord.ui.View):
    def __init__(self, question: dict, scores: dict[int, int]):
        super().__init__(timeout=16)
        self.question = question
        self.scores = scores
        self.answered: set[int] = set()
        self.first_winner: int | None = None

        for idx, opt in enumerate(question["options"]):
            btn = discord.ui.Button(label=str(opt)[:80], style=discord.ButtonStyle.primary)
            btn.callback = self._cb(idx)
            self.add_item(btn)

    def _cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            uid = interaction.user.id
            if uid in self.answered:
                await interaction.response.send_message("أجبت في هذه الجولة بالفعل.", ephemeral=True)
                return
            self.answered.add(uid)
            if idx == self.question["answer"]:
                bonus = 25 if self.first_winner is None else 10
                if self.first_winner is None:
                    self.first_winner = uid
                self.scores[uid] = self.scores.get(uid, 0) + bonus
                await interaction.response.send_message(f"✅ صحيح! **+{bonus}** نقاط.", ephemeral=True)
            else:
                await interaction.response.send_message("❌ خاطئة.", ephemeral=True)

        return cb


async def run_trivia_marathon(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
    rounds: int = 8,
    include_ai: bool = True,
):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(
                embed=MjrmTheme.embed(
                    "⚠️ الروم مشغول",
                    "توجد فعالية جماعية نشطة الآن في هذه القناة. استخدم `/ايقاف` لإنهائها.",
                    MjrmTheme.DANGER,
                )
            )
            return

        rounds = max(3, min(rounds, 12))
        pool = _pick_non_repeating(MARATHON_BANK, USED_MARATHON_IDS, rounds)
        if include_ai and random.random() < 0.6:
            ai_q = await generate_trivia_ai()
            if ai_q:
                pool[-1] = {"category": "🤖 ذكاء اصطناعي", **ai_q}

        scores: dict[int, int] = {}
        await channel.send(
            embed=MjrmTheme.embed(
                "🔥 ماراثون MJRM الجماعي",
                f"الجولات: **{rounds}** • الأسرع **+25**، والصحيح **+10** (استخدم `/ايقاف` في أي وقت).",
                MjrmTheme.PRIMARY,
            )
        )

        was_stopped = False
        for i, q in enumerate(pool, start=1):
            if ch_id in STOP_REQUESTS:
                was_stopped = True
                break

            view = MarathonRoundView(q, scores)
            emb = MjrmTheme.embed(
                f"🧠 الجولة {i}/{rounds} — {q['category']}",
                f"**{q['q']}**",
                MjrmTheme.GOLD,
            )
            msg = await channel.send(embed=emb, view=view)

            for _ in range(16):
                if ch_id in STOP_REQUESTS:
                    was_stopped = True
                    break
                await asyncio.sleep(1)

            for item in view.children:
                item.disabled = True
            try:
                await msg.edit(
                    embed=MjrmTheme.embed(
                        f"⏱️ انتهت الجولة {i}",
                        f"الإجابة الصحيحة: **{q['options'][q['answer']]}**",
                        MjrmTheme.DARK,
                    ),
                    view=view,
                )
            except discord.HTTPException:
                pass

            if was_stopped:
                break

        if not scores:
            title = "🛑 تم إيقاف الماراثون" if was_stopped else "🏁 انتهى الماراثون"
            await channel.send(embed=MjrmTheme.embed(title, "لم يسجل أحد نقاطاً.", MjrmTheme.DARK))
            return

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, (uid, pts) in enumerate(ranked[:10]):
            db.add_points(uid, pts, is_win=(idx == 0))
            badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
            lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

        title = "🛑 نتائج الماراثون (توقف مبكر)" if was_stopped else "🏆 لوحة تتويج الماراثون"
        await channel.send(embed=MjrmTheme.embed(title, "\n".join(lines), MjrmTheme.SUCCESS))


async def run_where_is_game(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(
                embed=MjrmTheme.embed(
                    "⚠️ الروم مشغول",
                    "توجد فعالية جماعية نشطة الآن. استخدم `/ايقاف` لإنهائها.",
                    MjrmTheme.DANGER,
                )
            )
            return

        scores: dict[int, int] = {}
        was_stopped = False
        round_num = 0

        await channel.send(
            embed=MjrmTheme.embed(
                "🗺️ تحدي «خمّن أين؟» المفتوح",
                "الأسئلة مستمرة بدون حد • أول إجابة صحيحة **+45** • اكتب `/ايقاف` لإنهاء التحدي وإعلان النتائج.",
                MjrmTheme.PRIMARY,
            )
        )

        while True:
            if ch_id in STOP_REQUESTS:
                was_stopped = True
                break

            round_num += 1
            item = _pick_non_repeating(WHERE_IS_BANK, USED_WHERE_IDS, 1)[0]
            emb = MjrmTheme.embed(
                f"🗺️ الجولة {round_num} — خمّن أين؟",
                f"{item['clues'][0]}\n\nاكتب اسم المكان أو الدولة في الشات (25 ثانية • **+45**).",
                MjrmTheme.PRIMARY,
            )
            if item.get("image_url"):
                emb.set_image(url=item["image_url"])
            await channel.send(embed=emb)

            accepted = {a.strip().lower() for a in item["answers"]}

            def check(m: discord.Message) -> bool:
                if m.author.bot or m.channel != channel:
                    return False
                g = m.content.strip().lower()
                return g in accepted or any(a in g for a in accepted if len(a) >= 4)

            hint_task = asyncio.create_task(_delayed_clue(channel, item["clues"][1], 12))
            wait_task = asyncio.create_task(bot.wait_for("message", timeout=25.0, check=check))
            win_msg = None

            try:
                while not wait_task.done():
                    if ch_id in STOP_REQUESTS:
                        was_stopped = True
                        wait_task.cancel()
                        break
                    await asyncio.sleep(1)

                if not was_stopped:
                    win_msg = await wait_task
            except asyncio.TimeoutError:
                await channel.send(
                    embed=MjrmTheme.embed("⌛ انتهى الوقت", f"المكان: **{item['display']}**.", MjrmTheme.DARK)
                )
            except asyncio.CancelledError:
                pass
            finally:
                if not hint_task.done():
                    hint_task.cancel()
                if not wait_task.done():
                    wait_task.cancel()

            if win_msg is not None:
                scores[win_msg.author.id] = scores.get(win_msg.author.id, 0) + 45
                await channel.send(
                    embed=MjrmTheme.embed(
                        "🧭 إجابة صحيحة!",
                        f"الفائز: {win_msg.author.mention} — **{item['display']}**\n🪙 **+45**",
                        MjrmTheme.SUCCESS,
                    )
                )

            if was_stopped or ch_id in STOP_REQUESTS:
                was_stopped = True
                break

            await asyncio.sleep(2)

        if not scores:
            title = "🛑 تم إيقاف التحدي" if was_stopped else "🏁 انتهى التحدي"
            await channel.send(embed=MjrmTheme.embed(title, "لم يسجل أحد نقاطاً.", MjrmTheme.DARK))
            return

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, (uid, pts) in enumerate(ranked[:10]):
            db.add_points(uid, pts, is_win=(idx == 0))
            badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
            lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

        title = "🛑 نتائج «خمّن أين؟»" if was_stopped else "🏆 لوحة تتويج «خمّن أين؟»"
        await channel.send(embed=MjrmTheme.embed(title, "\n".join(lines), MjrmTheme.SUCCESS))


async def _delayed_clue(channel: discord.abc.Messageable, clue: str, delay: float):
    try:
        await asyncio.sleep(delay)
        await channel.send(embed=MjrmTheme.embed("💡 تلميح ثانٍ", clue, MjrmTheme.GOLD))
    except asyncio.CancelledError:
        pass


async def run_photo_quiz(
    channel: discord.abc.Messageable,
    bot: discord.Client,
    db: Database,
):
    ch_id = getattr(channel, "id", 0)
    with ChannelGuard(ch_id) as ok:
        if not ok:
            await channel.send(
                embed=MjrmTheme.embed(
                    "⚠️ الروم مشغول",
                    "توجد فعالية جماعية نشطة الآن. استخدم `/ايقاف` لإنهائها.",
                    MjrmTheme.DANGER,
                )
            )
            return

        scores: dict[int, int] = {}
        was_stopped = False
        round_num = 0

        await channel.send(
            embed=MjrmTheme.embed(
                "📸 تحدي الصور المفتوح",
                "الأسئلة مستمرة بدون حد • أول إجابة صحيحة **+40** • اكتب `/ايقاف` لإنهاء التحدي وإعلان النتائج.",
                MjrmTheme.PRIMARY,
            )
        )

        while True:
            if ch_id in STOP_REQUESTS:
                was_stopped = True
                break

            round_num += 1
            item = _pick_non_repeating(PHOTO_QUIZ_BANK, USED_PHOTO_IDS, 1)[0]
            emb = MjrmTheme.embed(
                f"🖼️ الجولة {round_num} — {item['title']}",
                f"{item['hint']}\n\nأول إجابة صحيحة **+40** (20 ثانية).",
                MjrmTheme.PRIMARY,
            )
            if item.get("image_url"):
                emb.set_image(url=item["image_url"])
            await channel.send(embed=emb)

            accepted = {a.strip().lower() for a in item["answers"]}

            def check(m: discord.Message) -> bool:
                if m.author.bot or m.channel != channel:
                    return False
                g = m.content.strip().lower()
                return g in accepted or any(a in g for a in accepted if len(a) >= 4)

            wait_task = asyncio.create_task(bot.wait_for("message", timeout=20.0, check=check))
            win_msg = None

            try:
                while not wait_task.done():
                    if ch_id in STOP_REQUESTS:
                        was_stopped = True
                        wait_task.cancel()
                        break
                    await asyncio.sleep(1)

                if not was_stopped:
                    win_msg = await wait_task
            except asyncio.TimeoutError:
                await channel.send(
                    embed=MjrmTheme.embed("⏰ انتهى الوقت", f"الإجابة: **{item['display']}**.", MjrmTheme.DARK)
                )
            except asyncio.CancelledError:
                pass
            finally:
                if not wait_task.done():
                    wait_task.cancel()

            if win_msg is not None:
                scores[win_msg.author.id] = scores.get(win_msg.author.id, 0) + 40
                await channel.send(
                    embed=MjrmTheme.embed(
                        "📸 أسرع عين!",
                        f"الفائز: {win_msg.author.mention} — **{item['display']}**\n🪙 **+40**",
                        MjrmTheme.SUCCESS,
                    )
                )

            if was_stopped or ch_id in STOP_REQUESTS:
                was_stopped = True
                break

            await asyncio.sleep(2)

        if not scores:
            title = "🛑 تم إيقاف التحدي" if was_stopped else "🏁 انتهى التحدي"
            await channel.send(embed=MjrmTheme.embed(title, "لم يسجل أحد نقاطاً.", MjrmTheme.DARK))
            return

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for idx, (uid, pts) in enumerate(ranked[:10]):
            db.add_points(uid, pts, is_win=(idx == 0))
            badge = medals[idx] if idx < 3 else f"`#{idx+1}`"
            lines.append(f"{badge} <@{uid}> — **{pts}** نقطة")

        title = "🛑 نتائج تحدي الصور" if was_stopped else "🏆 لوحة تتويج تحدي الصور"
        await channel.send(embed=MjrmTheme.embed(title, "\n".join(lines), MjrmTheme.SUCCESS))