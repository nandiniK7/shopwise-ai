"use client";

import { ArrowLeft, PackageSearch } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { EmptyState, ErrorState, PageLoader } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useProduct } from "@/hooks/use-catalogue";
import { ApiError, describeError } from "@/lib/api/errors";

import { DemoNotice } from "./demo-notice";
import { OffersTable } from "./offers-table";

export function ProductDetailView() {
  const { productId } = useParams<{ productId: string }>();
  const { data: product, isPending, isError, error, refetch, isRefetching } = useProduct(productId);

  if (isPending) return <PageLoader label="Loading the product…" />;
  if (isError) {
    const missing = error instanceof ApiError && (error.status === 404 || error.status === 422);
    return missing ? (
      <EmptyState
        icon={PackageSearch}
        title="Product not found"
        description="It may have been removed from the catalogue, or the link is wrong."
        action={
          <Button asChild variant="outline">
            <Link href="/products">Back to products</Link>
          </Button>
        }
      />
    ) : (
      <ErrorState
        title="We couldn't load this product"
        message={describeError(error)}
        onRetry={() => void refetch()}
        retrying={isRefetching}
      />
    );
  }

  return (
    <div className="space-y-6">
      <Link
        href="/products"
        className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden /> Products
      </Link>
      <header className="space-y-2">
        <h1 className="text-3xl font-semibold break-words">{product.name}</h1>
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <Badge variant="secondary">{product.package.label}</Badge>
          {product.brand ? <span>Brand: {product.brand.name}</span> : <span>Unbranded</span>}
          {product.variant ? <Badge variant="outline">{product.variant}</Badge> : null}
          <span aria-hidden>·</span>
          <span>{product.category.name}</span>
        </div>
      </header>
      <DemoNotice />
      <section aria-labelledby="offers-heading" className="space-y-3">
        <h2 id="offers-heading" className="text-lg font-semibold">
          Prices at demo shops
        </h2>
        <OffersTable offers={product.offers} caption={`Offers for ${product.name}`} />
      </section>
    </div>
  );
}
