import { NextRequest, NextResponse } from 'next/server';
import { isRecoveryPreview } from '@/lib/application-profile';

/**
 * Server-Side Website Lead Ingestion Handler
 * ===========================================
 * Provides a secure intermediary between the public website client and
 * the production FastAPI Lead Capture Hub (`/api/v1/public/lead-capture/{token}`).
 *
 * Security Guarantees:
 * 1. Token Isolation: `WEBSITE_LEAD_SOURCE_TOKEN` is kept strictly server-side
 *    and NEVER exposed in client browser bundles or scripts.
 * 2. Honeypot Protection: Silently drops bot spam submissions.
 * 3. Validation: Enforces required contact parameters before dispatch.
 * 4. Error Handling: Normalizes backend responses for safe display to users.
 */
export async function POST(req: NextRequest) {
  if (isRecoveryPreview()) return NextResponse.json({ success: false, error: 'Contact requests are unavailable in this preview.' },
    { status: 503, headers: { 'Cache-Control': 'no-store' } });
  try {
    const body = await req.json();
    if (!body || typeof body !== 'object' || Array.isArray(body)) {
      return NextResponse.json({ success: false, error: 'Please provide valid contact details.' }, { status: 422 });
    }

    // 1. Bot Honeypot Check
    if (body._hp_trap || body.website_url_hp) {
      return NextResponse.json({
        success: true,
        message: 'Request received successfully.',
        status: 'accepted',
      });
    }

    // 2. Validate Contact Fields
    const name = typeof body.name === 'string' ? body.name.trim() : '';
    const email = typeof body.email === 'string' ? body.email.trim() : '';
    const phone = typeof body.phone === 'string' ? body.phone.trim() : '';
    const company = typeof body.company === 'string' ? body.company.trim() : '';
    const message = typeof body.message === 'string' ? body.message.trim() : '';
    const volume = typeof body.leadsPerMonth === 'string' ? body.leadsPerMonth.trim() : '';

    if (!name) {
      return NextResponse.json(
        { success: false, error: 'Full Name is required.' },
        { status: 422 }
      );
    }

    if (!email && !phone) {
      return NextResponse.json(
        { success: false, error: 'Please provide at least a phone number or email address.' },
        { status: 422 }
      );
    }
    if (name.length > 255 || email.length > 254 || phone.length > 32 || company.length > 255 || message.length > 4000 || volume.length > 50 || (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))) {
      return NextResponse.json({ success: false, error: 'Please check your contact details and message length.' }, { status: 422 });
    }

    // 3. Resolve Server-Side Source Token
    const sourceToken = process.env.WEBSITE_LEAD_SOURCE_TOKEN;
    if (!sourceToken) {
      return NextResponse.json(
        {
          success: false,
          error: 'Quote requests are temporarily unavailable. Please try again later.',
        },
        { status: 503 }
      );
    }

    // 4. Resolve API Base URL
    const rawApiUrl =
      process.env.BACKEND_INTERNAL_URL || process.env.INTERNAL_API_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      'http://localhost:8000/api/v1';
    const cleanBase = rawApiUrl.replace(/\/$/, '');
    const apiBase = cleanBase.endsWith('/api/v1') ? cleanBase : `${cleanBase}/api/v1`;
    const targetUrl = `${apiBase}/public/lead-capture/${encodeURIComponent(sourceToken)}`;

    // 5. Construct Normalized Payload
    const requirementSummary = [
      company ? `Agency: ${company}` : '',
      volume ? `Volume: ${volume}` : '',
      message ? `Notes: ${message}` : '',
    ]
      .filter(Boolean)
      .join(' | ') || 'Website Enterprise Pricing Inquiry';

    const capturePayload = {
      name,
      email: email || null,
      phone: phone || null,
      requirement: requirementSummary,
      message: message || null,
      property_type: 'commercial',
      transaction_type: 'subscription',
      currency: 'INR',
      custom_fields: {
        company: company || null,
        leads_per_month: volume || null,
        inquiry_type: 'enterprise_custom_pricing',
      },
      utm_source: body.utm_source || 'website',
      utm_medium: body.utm_medium || 'pricing_modal',
      utm_campaign: body.utm_campaign || 'enterprise_quote',
      marketing_consent: false,
      email_consent: body.allow_contact === true && Boolean(email),
      whatsapp_consent: false,
      idempotency_key: body.idempotency_key || undefined,
    };

    // Forward client IP if available
    const clientIp =
      req.headers.get('x-forwarded-for')?.split(',')[0].trim() ||
      req.headers.get('x-real-ip') ||
      '127.0.0.1';

    // 6. Forward Request to Production Backend
    const backendResponse = await fetch(targetUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        'X-Forwarded-For': clientIp,
      },
      body: JSON.stringify(capturePayload),
      cache: 'no-store',
      signal: AbortSignal.timeout(10000),
    });

    const responseData = await backendResponse.json().catch(() => null);

    if (!backendResponse.ok) {
      const errorMessage =
        (responseData && (typeof responseData.detail === 'string' ? responseData.detail : typeof responseData.message === 'string' ? responseData.message : null)) ||
        `Submission failed with status ${backendResponse.status}.`;

      return NextResponse.json(
        { success: false, error: errorMessage },
        { status: backendResponse.status }
      );
    }

    return NextResponse.json({
      success: true,
      status: 'accepted',
      data: responseData?.data || responseData,
    });
  } catch (error: any) {
    return NextResponse.json(
      {
        success: false,
        error: 'Your request could not be saved. Please try again.',
      },
      { status: 500 }
    );
  }
}
