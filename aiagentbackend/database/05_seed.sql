-- =====================================================================================
-- 05_seed.sql  -  starting data: the 4 plans, 8 workflow templates and the settings row.
-- Adds them only when they are missing, so it never overwrites your own changes.
-- =====================================================================================

INSERT INTO workspace_settings (id, data) VALUES (1, '{}'::jsonb) ON CONFLICT (id) DO NOTHING;

INSERT INTO plans (name, tagline, price_month, price_year, features, limits, is_popular, sort_order) VALUES
 ('Free Plan', 'For individuals getting started', 0, 0,
  ARRAY['Up to 5 social accounts','50 AI content generations / mo','10 video generations / mo','Basic workflows (3)','Community support'],
  '{"social_accounts":5,"ai_content":50,"video":10,"workflows":3,"storage_gb":1,"api_requests":50000,"team_members":1}', FALSE, 1),
 ('Pro Plan', 'For creators & professionals', 499, 4990,
  ARRAY['Up to 15 social accounts','1,000 AI content generations / mo','100 video generations / mo','Advanced workflows (unlimited)','Analytics & reports','Priority support'],
  '{"social_accounts":15,"ai_content":1000,"video":100,"workflows":-1,"storage_gb":10,"api_requests":1000000,"team_members":1}', TRUE, 2),
 ('Business Plan', 'For teams & growing brands', 1499, 14990,
  ARRAY['Up to 50 social accounts','5,000 AI content generations / mo','500 video generations / mo','Team collaboration (up to 10 users)','Advanced analytics & export','Integration & API access'],
  '{"social_accounts":50,"ai_content":5000,"video":500,"workflows":-1,"storage_gb":100,"api_requests":10000000,"team_members":10}', FALSE, 3),
 ('Enterprise Plan', 'For organizations & agencies', 4999, 49990,
  ARRAY['Unlimited social accounts','Unlimited AI content generations','Unlimited video generations','Team & role management','Dedicated account manager','SLA & priority support'],
  '{"social_accounts":-1,"ai_content":-1,"video":-1,"workflows":-1,"storage_gb":5000,"api_requests":50000000,"team_members":-1}', FALSE, 4)
ON CONFLICT (name) DO NOTHING;

INSERT INTO workflow_templates (name, description, category, platforms, steps, post_format, prompt_template, tags, is_popular)
SELECT * FROM (VALUES
 ('AI Social Media Campaign', 'Generate content, visuals and schedule across platforms.', 'content',
   ARRAY['instagram','facebook','youtube','linkedin','x'], ARRAY['Input','AI Generate','Schedule','Publish'], 'post',
   'Create a social media campaign post about: ', ARRAY['Content','Automation'], TRUE),
 ('Weekly Content Planner', 'Plan a week of AI-powered posts with captions & visuals.', 'content',
   ARRAY['instagram','facebook','youtube','linkedin'], ARRAY['Input','AI Generate','Schedule'], 'carousel',
   'Plan this week''s post about: ', ARRAY['Planning','Content'], FALSE),
 ('AI Video Reel Creation', 'Generate short-form videos from your ideas or blog.', 'video',
   ARRAY['instagram','youtube','tiktok'], ARRAY['Input','AI Generate','Publish'], 'reel',
   'Make a 15 second reel about: ', ARRAY['Video','AI Generation'], FALSE),
 ('Auto Publish Workflow', 'Create, approve and publish (with scheduling).', 'automation',
   ARRAY['instagram','facebook','linkedin','x'], ARRAY['Input','AI Generate','Approve','Publish'], 'post',
   'Write a post about: ', ARRAY['Automation','Publishing'], FALSE),
 ('Product Promotion', 'Create product posts, reels and ad creatives.', 'social',
   ARRAY['instagram','facebook','youtube'], ARRAY['Input','AI Generate','Publish'], 'image',
   'Promote this product: ', ARRAY['Marketing','E-commerce'], FALSE),
 ('Blog to Social Posts', 'Convert a blog or article into multiple social posts.', 'social',
   ARRAY['linkedin','x'], ARRAY['Input','AI Generate','Publish'], 'post',
   'Turn this article into social posts: ', ARRAY['Repurpose','Content'], FALSE),
 ('Trending Topics Generator', 'Generate ready-to-post content on a trending topic.', 'content',
   ARRAY['instagram','facebook','tiktok'], ARRAY['Input','AI Generate','Publish'], 'post',
   'Write a trending post about: ', ARRAY['Trends','AI Content'], FALSE),
 ('Event & Festival Posts', 'Create event, festival and special day content.', 'content',
   ARRAY['instagram','facebook','youtube','linkedin'], ARRAY['Input','AI Generate','Schedule','Publish'], 'image',
   'Create a festival greeting post for: ', ARRAY['Seasonal','Content'], FALSE)
) AS t(name, description, category, platforms, steps, post_format, prompt_template, tags, is_popular)
WHERE NOT EXISTS (SELECT 1 FROM workflow_templates);
