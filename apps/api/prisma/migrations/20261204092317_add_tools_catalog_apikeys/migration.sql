-- AlterTable
ALTER TABLE "catalog_sources" ADD COLUMN     "category" TEXT NOT NULL DEFAULT 'domain_demo',
ADD COLUMN     "cols" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "column_dictionary" JSONB,
ADD COLUMN     "coverage_geo" TEXT,
ADD COLUMN     "coverage_temporal" TEXT,
ADD COLUMN     "dataset_kind" TEXT NOT NULL DEFAULT 'tabular',
ADD COLUMN     "description" TEXT,
ADD COLUMN     "license" TEXT NOT NULL DEFAULT 'CC0-1.0',
ADD COLUMN     "recommended_tools" TEXT[] DEFAULT ARRAY[]::TEXT[],
ADD COLUMN     "rows" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "source_name" TEXT NOT NULL DEFAULT 'Pipeverse',
ADD COLUMN     "source_url" TEXT,
ADD COLUMN     "summary" TEXT,
ADD COLUMN     "tags" TEXT[] DEFAULT ARRAY[]::TEXT[],
ADD COLUMN     "update_frequency" TEXT NOT NULL DEFAULT 'static';

-- AlterTable
ALTER TABLE "datasets" ADD COLUMN     "catalog_slug" TEXT;

-- CreateTable
CREATE TABLE "api_keys" (
    "id" TEXT NOT NULL,
    "workspace_id" TEXT NOT NULL,
    "created_by_id" TEXT,
    "name" TEXT NOT NULL,
    "key_prefix" TEXT NOT NULL,
    "key_hash" TEXT NOT NULL,
    "scopes" TEXT[] DEFAULT ARRAY['tools:read', 'tools:write']::TEXT[],
    "rate_limit_per_min" INTEGER NOT NULL DEFAULT 60,
    "last_used_at" TIMESTAMP(3),
    "expires_at" TIMESTAMP(3),
    "revoked_at" TIMESTAMP(3),
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "api_keys_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "tool_audit_logs" (
    "id" TEXT NOT NULL,
    "workspace_id" TEXT NOT NULL,
    "api_key_id" TEXT,
    "user_id" TEXT,
    "caller_type" TEXT NOT NULL,
    "tool_name" TEXT NOT NULL,
    "dataset_version_id" TEXT,
    "status" TEXT NOT NULL,
    "duration_ms" INTEGER NOT NULL,
    "input_summary" JSONB,
    "error_message" TEXT,
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "tool_audit_logs_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "api_keys_key_hash_key" ON "api_keys"("key_hash");

-- CreateIndex
CREATE INDEX "api_keys_workspace_id_created_at_idx" ON "api_keys"("workspace_id", "created_at" DESC);

-- CreateIndex
CREATE INDEX "tool_audit_logs_workspace_id_created_at_idx" ON "tool_audit_logs"("workspace_id", "created_at" DESC);

-- CreateIndex
CREATE INDEX "tool_audit_logs_tool_name_idx" ON "tool_audit_logs"("tool_name");

-- CreateIndex
CREATE INDEX "catalog_sources_category_idx" ON "catalog_sources"("category");

-- AddForeignKey
ALTER TABLE "api_keys" ADD CONSTRAINT "api_keys_workspace_id_fkey" FOREIGN KEY ("workspace_id") REFERENCES "workspaces"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "tool_audit_logs" ADD CONSTRAINT "tool_audit_logs_workspace_id_fkey" FOREIGN KEY ("workspace_id") REFERENCES "workspaces"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "tool_audit_logs" ADD CONSTRAINT "tool_audit_logs_api_key_id_fkey" FOREIGN KEY ("api_key_id") REFERENCES "api_keys"("id") ON DELETE SET NULL ON UPDATE CASCADE;
