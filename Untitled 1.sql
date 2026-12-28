USE ROLE ACCOUNTADMIN;
USE DATABASE FACETUNE_DB;
USE SCHEMA PUBLIC;

CREATE NETWORK RULE dbt_network_rule
    MODE = EGRESS
    TYPE = HOST_PORT
    VALUE_LIST = (
        'hub.getdbt.com',
        'codeload.github.com'
    );

CREATE EXTERNAL ACCESS INTEGRATION dbt_ext_access
    ALLOWED_NETWORK_RULES = (
        FACETUNE_DB.PUBLIC.dbt_network_rule
    )
    ENABLED = TRUE;