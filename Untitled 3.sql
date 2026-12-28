SELECT *
FROM SEMANTIC_VIEW(
    FACETUNE_DB.SEMANTIC.SV_TRIAL_CONVERSION
    METRICS
        trials.total_trials,
        trials.eligible_trials,
        trials.converted_users,
        trials.trial_to_paid_conversion_rate
);