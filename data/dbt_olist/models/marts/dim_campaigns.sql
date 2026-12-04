select
    campaign_id,
    campaign_name,
    channel,
    start_date,
    end_date,
    target_state,
    spend
from {{ ref('stg_marketing_campaigns') }}