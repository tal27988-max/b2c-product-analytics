# B2C Analytics AI Agent — תיעוד בעברית

**משאלות עסקיות בשפה טבעית למדדים מבוקרים ב־Snowflake.**

הרכיב מרחיב את [פרויקט הדאטה הראשי](../README.md) באמצעות סוכן AI בפייתון ושכבה סמנטית ב־Snowflake המנוהלת באמצעות dbt. משתמש עסקי יכול לשאול מה שיעור ההמרה מתקופת ניסיון לתשלום, בלי להכיר SQL או את מבנה המחסן. הסוכן שולף מדד מוגדר מראש באמצעות פונקציה מבוקרת, ולא מייצר SQL חופשי.

[English documentation](README.md)

## 1. הבעיה העסקית ומטרת הפרויקט

גם כאשר קיימים מחסן נתונים ומודלים איכותיים, משתמשים עסקיים תלויים לעיתים באנליסטים שיתרגמו שאלות לשאילתות. חישוב אותו KPI בדרכים שונות עלול ליצור חוסר עקביות. חיבור ישיר של LLM לטבלאות מוסיף סיכונים: חיבורים שגויים, המצאת נתונים והרשאות עודפות.

המטרה היא להדגים תשתית AI-ready שבה שכבת הדאטה אחראית להגדרות העסקיות, המודל מבין את כוונת המשתמש ופייתון מבצע שליפה מבוקרת. בחרנו להתחיל במדד אחד, ברמה כללית או לפי מדינה אחת, כדי להוכיח את התהליך מקצה לקצה לפני הרחבתו.

| שאלה עסקית | תשובה שנצפתה בפועל |
|---|---|
| What is our trial-to-paid conversion rate? | 58.76% (גרסה ראשונית) |
| What is our trial-to-paid conversion rate in Israel? | 59.31% (גרסה עם פרמטרים) |
| What is our total revenue? | המדד אינו זמין; לא הופעלה פונקציית שליפה (גרסה ראשונית) |

אלה נתוני פרויקט התרגול ולא נתוני פעילות מסחרית אמיתית. הממשק הנוכחי הוא CLI מקומי; Streamlit טרם מומש.

## 2. ארכיטקטורת הפתרון

```mermaid
flowchart TD
    R[Raw product data] --> B[Bronze: raw tables]
    B --> S[Silver: cleaning and deduplication]
    S --> I[Intermediate: business logic]
    I --> G[Gold: facts and dimensions]
    G --> V[Snowflake Semantic View]
    U[Business user] --> P[Python CLI agent]
    P -->|Question and tool schema| L[OpenAI Responses API]
    L -->|Function name and JSON arguments| P
    P -->|Restricted role and parameterized SQL| V
    V -->|Aggregated metric| P
    P -->|Structured tool result| L
    L -->|Grounded answer| P
    P --> U
```

יש להבחין בין תהליך בניית הנתונים לתהליך המענה לשאלה. dbt בונה את המודלים ואת ה־Semantic View; בזמן השאלה הסוכן משתמש בתוצרים הקיימים. המודל אינו צריך להכיר את החיבורים הפיזיים בין הטבלאות או את פרטי ההתחברות למחסן.

| רכיב | אחריות |
|---|---|
| Snowflake | מחסן נתונים, שכבה סמנטית, מחשוב והרשאות |
| dbt | טרנספורמציות, מידול, בדיקות ופריסת השכבה הסמנטית |
| Python | ניהול הפעלת הכלים, פרמטרים וחיבור למחסן |
| OpenAI Responses API | הבנת כוונה, חילוץ פרמטרים וניסוח תשובה |
| Git / GitHub | ניהול גרסאות ותיעוד |
| Streamlit | ממשק שיחה מקומי מתוכנן |

## 3. מה בנינו בפועל — מהדאטה ועד ל־AI

### 3.1 תשתית הנתונים הקיימת

ארכיטקטורת Medallion שומרת את המקור ב־Bronze, מנקה ומסירה כפילויות ב־Silver, מרכזת לוגיקה חוזרת ב־Intermediate ומפרסמת Facts ו־Dimensions ב־Gold. הסוכן נשען על שני מודלים קיימים ולא משכפל את הלוגיקה העסקית:

| מודל | Grain | תפקיד |
|---|---|---|
| `fct_trial_conversion` | רשומה למשתמש | ספירת ניסיונות, ניסיונות זכאים והמרות |
| `dim_users` | רשומה למשתמש | מדינה, פלטפורמה, ערוץ רכישה וקבוצת הרשמה |

הקשר ביניהם הוא `user_id`. בדיקות איכות הנתונים של dbt שייכות לפרויקט הראשי; לא הרצנו מחדש את כל הבדיקות במסגרת הרחבת ה־AI.

### 3.2 בניית Semantic Layer

טבלת Gold מספקת את הנתונים; השכבה הסמנטית מגדירה כיצד לפרש אותם באופן עקבי. יצרנו `FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION` באמצעות חבילת `Snowflake-Labs/dbt_semantic_view` בגרסה 1.0.3, בסביבת Snowflake Workspaces עם dbt 1.9.4. לצורך התקנת החבילה הגדרנו External Access Integration לגישה לכתובות החבילה.

הגדרנו ארבעה Dimensions: `country`, `platform`, `acquisition_channel`, `signup_cohort`; וארבעה Metrics: `total_trials`, `eligible_trials`, `converted_users`, `trial_to_paid_conversion_rate`. הסוכן הנוכחי חושף רק את שיעור ההמרה ואת פילוח המדינה.

```sql
SUM(converted_count) * 100.0 / NULLIF(SUM(eligible_trial_count), 0)
```

המכנה כולל רק ניסיונות זכאים להמרה. החישוב הוא יחס בין סכומים ולא ממוצע שיעורי המרה של מדינות. `NULLIF` מונע חלוקה באפס. כך ההגדרה העסקית נשארת בשכבת הדאטה ולא בפרומפט או בפייתון.

ההרצה `dbt run --select sv_trial_conversion` הסתיימה בהצלחה.

### 3.3 חיבור Python לשירותים

בדקנו בנפרד את OpenAI API ואת Snowflake Connector לפני שילובם. השתמשנו ב־PyCharm, בסביבה וירטואלית ובקובץ `.env` מקומי בשורש הפרויקט. תחילה אימתנו את החיבור למחסן באמצעות משתמש אישי ו־MFA, ולאחר מכן עברנו למשתמש שירות ייעודי.

### 3.4 Tool Calling והוספת פרמטרים

הגדרנו פונקציה אחת, `get_trial_conversion_rate(country=None)`, עם JSON Schema במצב strict. המודל מחליט אם להפעיל אותה, ופייתון מריץ SQL מוגדר מראש. זה אינו Text-to-SQL.

בגרסה הראשונה הפונקציה החזירה מדד כללי בלבד. כאשר שאלנו על ישראל, המודל הפעיל את הכלי הכללי והחזיר נתון לא רלוונטי עם הסתייגות. בעקבות הבדיקה הוספנו פרמטר מדינה אופציונלי, שאילתה עם Bind Parameter והגדרת היקף גאוגרפי בתוצאה.

```mermaid
sequenceDiagram
    actor User
    participant Agent as Python agent
    participant LLM as OpenAI API
    participant SF as Snowflake semantic view
    User->>Agent: What is our conversion rate in Israel?
    Agent->>LLM: Question + tool definition
    LLM-->>Agent: get_trial_conversion_rate(country=IL)
    Agent->>SF: Predefined SQL with bound IL parameter
    SF-->>Agent: 59.307359
    Agent->>LLM: JSON metric result and scope
    LLM-->>Agent: Israel conversion rate is 59.31%
    Agent-->>User: Final answer
```

שאילתת המדינה משתמשת בממד הסמנטי ובפרמטר קשור:

```sql
SELECT trial_to_paid_conversion_rate
FROM SEMANTIC_VIEW(
    FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION
    DIMENSIONS users.country
    METRICS trials.trial_to_paid_conversion_rate
)
WHERE country = %s
```

פייתון מעביר בנפרד `(country,)`. כאשר הפרמטר null מופעלת שאילתה כללית נפרדת. התוצאה כוללת שם מדד, ערך או null, יחידה, מדינה, היקף ומקור. המודל מנסח תשובה על בסיס התוצאה ואינו מחשב בעצמו את המדד.

## 4. החלטות הנדסיות ואבטחת מידע

| החלטה | למה בחרנו בה |
|---|---|
| Semantic View במקום חישוב בפרומפט | עקביות ושימוש חוזר בהגדרות עסקיות |
| פונקציות מוגדרות במקום SQL חופשי | משטח שליפה מוגבל וצפוי |
| Bind Parameter | מניעת SQL Injection דרך ערך המדינה |
| משתמש שירות ותפקיד ייעודיים | הפרדה בין הרשאות אפליקציה לניהול אישי |
| מפתח RSA מוצפן | הזדהות של שירות ללא MFA אישי בכל חיבור |
| MVP של מדד אחד | אימות התהליך לפני הרחבת המורכבות |

למשתמש `B2C_AI_SERVICE` הוקצה התפקיד `B2C_AI_READER`, עם USAGE על `COMPUTE_WH`, על `FACETUNE_DB` ועל `SEMANTIC`, ו־SELECT על ה־Semantic View. בקוד ביטלנו Secondary Roles. בדיקת גישה ישירה ל־Gold נחסמה. המפתח הפרטי מוצפן והסיסמה מוזנת ידנית. קובצי `.env`, המפתחות והסביבה הווירטואלית מוחרגים מ־Git.

מפתח OpenAI מוגבל ליכולות הנדרשות. הגדרנו בקרת הוצאות נפרדת ב־OpenAI ו־Resource Monitor ו־Auto Suspend ב־Snowflake. אלה מפחיתים חשיפה לעלויות, אך אינם מבטיחים מניעת כל חריגה.

הכלי שולח למודל תוצאות מצטברות ולא רשומות משתמש גולמיות או פרטי התחברות. ההנחיות למודל והסכמה הקשיחה מצמצמות Hallucinations אך אינן מבטיחות הבנת כוונה מושלמת. בסביבת ייצור נדרשים ניהול סודות, ניטור, בחינת מדיניות נתונים ובדיקות אוטומטיות נוספות.

## 5. בדיקות ותוצאות בפועל

בדקנו תחילה כל רכיב בנפרד, אחר כך את האינטגרציה, גבולות ההרשאות והתנהגות הסוכן מול שאלות עסקיות. בעקבות תוצאות הבדיקות שיפרנו את המימוש.

| בדיקה | תוצאה בפועל | סטטוס |
|---|---|---|
| פריסת Semantic View באמצעות dbt | המודל נבנה בהצלחה | PASS |
| שאילתה סמנטית ישירה | 2,829 ניסיונות; 2,493 זכאים; 1,465 המרות; 58.76% | PASS |
| פילוח ישיר למדינות | ישראל 59.31% ומדינות נוספות | PASS |
| חיבור OpenAI | התקבלה הגדרת המדד | PASS |
| חיבור Python ל־Snowflake | התקבל ערך המדד | PASS |
| התחברות RSA | משתמש השירות והתפקיד הנכונים | PASS |
| בדיקת הרשאה שלילית | גישה ל־Gold נחסמה, שגיאה 002003 (02000) | PASS לשאילתה שנבדקה |
| שאלה כללית, גרסה ראשונית | הפעלת כלי ותוצאה 58.76% | PASS |
| שאלה על הכנסות, גרסה ראשונית | ללא הפעלת כלי; הסבר על המגבלה | PASS |
| שאלה על ישראל, גרסה ראשונית | מדד כללי עם הסתייגות | PARTIAL — זוהה פער |
| שאלה על ישראל, גרסה מעודכנת | פרמטר IL ותוצאה 59.31% | PASS |
| רגרסיה לאחר השינוי | מדד כללי, מדדים ופילוחים לא נתמכים ומדינה ללא נתונים | PENDING |

בדיקת ההרשאות המקורית ציפתה ל־SQLSTATE אחר ולכן הדפיסה הודעת אימות; Snowflake ציין במפורש שאין הרשאות נדרשות ל־Gold. אלו בדיקות ידניות שנצפו בפועל, לא מערך אוטומטי. במהלך הרצות מוצלחות הופיעה אזהרת FutureWarning שאינה חוסמת את ההרצה.

### דוגמה מההרצה המוצלחת

```text
Ask a business question: What is our trial-to-paid conversion rate in Israel?
Executing tool: get_trial_conversion_rate
Tool arguments: {'country': 'IL'}
Private key passphrase:
AI Answer:
The trial-to-paid conversion rate in Israel is **59.31%**.
```

## 6. מבנה הפרויקט והוראות הרצה

```text
b2c-product-analytics/
├── b2c_product_analytics/  # dbt and semantic model
├── ai_agent/
│   ├── app.py
│   ├── requirements.txt
│   ├── README.md
│   └── README_HE.md
├── .gitignore
└── README.md              # Main project documentation
```

דרישות מקדימות: Semantic View, משתמש שירות ותפקיד מוגדרים, מפתח RSA פרטי מוצפן ומפתח OpenAI עם גישה למודל. ההוראות מיועדות לסביבה שכבר הוגדרה ואינן תסריט הקמה מלא של התשתית.

משורש הפרויקט ב־PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r ai_agent/requirements.txt
```

יש ליצור `.env` מקומי בשורש הפרויקט:

```dotenv
OPENAI_API_KEY=your_api_key
SNOWFLAKE_ACCOUNT=your_account_identifier
SNOWFLAKE_USER=B2C_AI_SERVICE
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=FACETUNE_DB
SNOWFLAKE_SCHEMA=SEMANTIC
SNOWFLAKE_ROLE=B2C_AI_READER
SNOWFLAKE_AUTHENTICATOR=SNOWFLAKE_JWT
SNOWFLAKE_PRIVATE_KEY_PATH=rsa_key.p8
```

יש לשמור את המפתח המוצפן בנתיב המקומי המוגדר, ולא להעלות סודות ל־Git. מריצים `python ai_agent/app.py`, מזינים שאלה ואת סיסמת המפתח כאשר מתבקשים. המודל ששימש בהרצות המוצלחות הוא `gpt-6.1-terra`; זמינותו תלויה בחשבון API.

## 7. מגבלות ושלבים להמשך

ה־CLI תומך במדד אחד, כללי או לפי מדינה אחת בשאלה. אין תמיכה ב־SQL חופשי, במספר מדדים, בהשוואות, בסינון זמן, בזיכרון שיחה מתמשך או בהרצה ללא התערבות. ממדים סמנטיים נוספים קיימים אך אינם חשופים בכלי.

השלבים הבאים: בניית ממשק Streamlit, בדיקות רגרסיה ומקרי חוסר נתונים, עדכון התיעוד בהתאם לתוצאות, בדיקת סודות ו־Commit. בדיקות אוטומטיות ופריסה לייצור אינן חלק מה־MVP הנוכחי.

## מחבר

Tal Cohen — Data / BI / Analytics Engineering

[GitHub repository](https://github.com/tal27988-max/b2c-product-analytics)
