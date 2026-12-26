-- Fictional study. Study cutoff is a year end, so age is exact by birth year.
-- The same clinical criteria apply in both mapping scenarios.
WITH base AS (
    SELECT p.person_id, s.care_site_name AS site
    FROM person p JOIN care_site s USING (care_site_id)
    WHERE CAST(strftime('%Y', :cutoff) AS INTEGER) - p.year_of_birth BETWEEN 18 AND 75
    AND EXISTS (
        SELECT 1 FROM observation_period op
        WHERE op.person_id = p.person_id
          AND op.observation_period_start_date <= date(:cutoff, '-364 days')
          AND op.observation_period_end_date >= :cutoff
    )
    AND (
        SELECT COUNT(DISTINCT c.condition_start_date)
        FROM condition_occurrence c
        WHERE c.person_id = p.person_id AND c.condition_concept_id = 201254
          AND c.condition_start_date BETWEEN date(:cutoff, '-364 days') AND :cutoff
    ) >= 2
),
responses AS (
    SELECT o.person_id, o.observation_date, r.normalized,
           MAX(o.observation_date) OVER (PARTITION BY o.person_id) AS last_date
    FROM observation o
    LEFT JOIN survey_rule r ON r.item = o.observation_source_value
        AND r.raw = o.value_source_value
        AND (:both = 1 OR r.item = 'v1.cgm')
    WHERE o.observation_source_value IN ('v1.cgm', 'v2.sensor')
      AND o.observation_date BETWEEN date(:cutoff, '-89 days') AND :cutoff
),
latest AS (
    SELECT person_id,
           CASE WHEN COUNT(normalized) < COUNT(*) THEN 'unmapped'
                WHEN COUNT(DISTINCT normalized) > 1 THEN 'conflict'
                ELSE MIN(normalized) END AS state
    FROM responses WHERE observation_date = last_date GROUP BY person_id
)
SELECT b.site, b.person_id, COALESCE(l.state, 'missing') AS state
FROM base b LEFT JOIN latest l USING (person_id)
ORDER BY b.person_id;
