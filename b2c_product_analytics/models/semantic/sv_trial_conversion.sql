TABLES (
    trials AS {{ ref('fct_trial_conversion') }}
        PRIMARY KEY (user_id),

    users AS {{ ref('dim_users') }}
        PRIMARY KEY (user_id)
)

RELATIONSHIPS (
    trials_to_users AS
        trials(user_id) REFERENCES users(user_id)
)

DIMENSIONS (
    users.country AS country,
    users.platform AS platform,
    users.acquisition_channel AS acquisition_channel,
    users.signup_cohort AS signup_cohort
)

METRICS (
    trials.total_trials AS
        SUM(trials.trial_count)
        COMMENT = 'Total number of users who started a trial',

    trials.eligible_trials AS
        SUM(trials.eligible_trial_count)
        COMMENT = 'Number of trial users eligible for conversion measurement',

    trials.converted_users AS
        SUM(trials.converted_count)
        COMMENT = 'Number of eligible trial users who converted to a paid subscription',

    trials.trial_to_paid_conversion_rate AS
        SUM(trials.converted_count) * 100.0 /
        NULLIF(SUM(trials.eligible_trial_count), 0)
        COMMENT = 'Percentage of eligible trial users who converted to a paid subscription. Returns a value between 0 and 100'
)

COMMENT = 'Semantic layer for trial conversion analytics'FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION