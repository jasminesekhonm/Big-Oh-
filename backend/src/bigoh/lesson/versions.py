"""Version constants that are part of every cache key.

Bump LESSON_SCHEMA_VERSION on any change to the Lesson models (then update the
fixtures and regenerate the frontend types). Bump PIPELINE_VERSION on any change
to a prompt in backend/prompts/ or to how a stage turns its input into output.
"""

LESSON_SCHEMA_VERSION = 2
PIPELINE_VERSION = 1
