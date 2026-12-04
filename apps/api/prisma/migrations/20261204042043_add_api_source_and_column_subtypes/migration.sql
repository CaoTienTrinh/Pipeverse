-- AlterEnum
ALTER TYPE "DatasetSource" ADD VALUE 'API';

-- AlterTable
ALTER TABLE "columns" ADD COLUMN     "inferred_sub_type" TEXT,
ADD COLUMN     "user_sub_type" TEXT;
