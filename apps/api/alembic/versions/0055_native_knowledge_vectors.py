"""Provision native vectors for the application's configured 768-dimensional embeddings.

Existing native vector columns and values are preserved; incompatible JSON is not coerced.
HNSW construction takes a table lock in the release transaction. Run in a maintenance window.
"""
from alembic import op
import sqlalchemy as sa

revision = "0055_native_knowledge_vectors"
down_revision = "0054_prospect_profile_tenancy"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    columns = {column["name"] for column in sa.inspect(bind).get_columns("knowledge_embeddings")}
    if "embedding" not in columns:
        op.execute("ALTER TABLE knowledge_embeddings ADD COLUMN embedding vector(768)")
    # Never truncate, pad, or reinterpret embeddings from a different model.
    dimensions = bind.execute(sa.text("SELECT atttypmod FROM pg_attribute WHERE attrelid = 'knowledge_embeddings'::regclass AND attname = 'embedding' AND NOT attisdropped")).scalar_one()
    if dimensions > 0:
        op.execute(sa.text("""
            UPDATE knowledge_embeddings SET embedding = embedding_json::text::vector
            WHERE embedding IS NULL AND embedding_json IS NOT NULL
              AND jsonb_typeof(embedding_json::jsonb) = 'array'
              AND jsonb_array_length(CASE WHEN jsonb_typeof(embedding_json::jsonb) = 'array' THEN embedding_json::jsonb ELSE '[]'::jsonb END) = :dimensions
              AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(embedding_json::jsonb) = 'array' THEN embedding_json::jsonb ELSE '[]'::jsonb END) value WHERE jsonb_typeof(value) != 'number')
        """).bindparams(dimensions=dimensions))
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("knowledge_embeddings")}
    if "ix_ke_vector_hnsw" not in indexes:
        op.execute("CREATE INDEX ix_ke_vector_hnsw ON knowledge_embeddings USING hnsw (embedding vector_cosine_ops)")


def downgrade():
    raise RuntimeError("Native vectors are preserved. Use reviewed forward recovery or an authorized backup restore.")
