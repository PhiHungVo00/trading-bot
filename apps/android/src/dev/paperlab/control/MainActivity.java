package dev.paperlab.control;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.*;
import java.net.URI;
import java.util.Locale;

public final class MainActivity extends Activity {
    private static final String LOCAL="http://127.0.0.1:8770";
    private static final int BACKGROUND = 0xFFFFFBF7;
    private static final int INK = 0xFF352D43;
    private static final int MUTED = 0xFF62576E;
    private static final int ACCENT = 0xFF7654A6;
    private String origin;
    private WebView page;
    private LinearLayout root;
    private TextView connectionStatus;
    private Button refreshButton;
    private String lastMainUrl;
    private String committedUrl;
    private String finishedUrl;
    private boolean loading;
    private boolean mainFrameFailed;
    private boolean visualPending;
    private long loadGeneration;
    private boolean vi;
    private String t(String a,String b){ return vi?a:b; }
    static String endpoint(String input){
        try {
            URI u=new URI(input.trim()).normalize();
            if (LOCAL.equals(u.toString()) || (LOCAL+"/").equals(u.toString())) return LOCAL;
            if (!"https".equals(u.getScheme()) || u.getHost()==null || u.getRawUserInfo()!=null ||
                (u.getRawPath()!=null && !u.getRawPath().isEmpty() && !"/".equals(u.getRawPath())) ||
                u.getRawQuery()!=null || u.getRawFragment()!=null || u.getPort()==0 || u.getPort()>65535) return null;
            return "https://"+u.getRawAuthority().toLowerCase(Locale.ROOT);
        } catch(Exception ignored){return null;}
    }
    private boolean allowed(Uri u){
        return origin!=null && (u.getScheme()+"://"+u.getEncodedAuthority()).equals(origin);
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);vi=Locale.getDefault().getLanguage().equals("vi");
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(BACKGROUND);
        getWindow().setStatusBarColor(BACKGROUND);getWindow().setNavigationBarColor(BACKGROUND);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        root.setOnApplyWindowInsetsListener((v,i)->{if(android.os.Build.VERSION.SDK_INT>=30){
            android.graphics.Insets d=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());root.setPadding(d.left,d.top,d.right,d.bottom);}return i;});
        setContentView(root);connect();
    }
    private void connect(){
        if(page!=null){root.removeView(page);page.destroy();page=null;}
        connectionStatus=null;refreshButton=null;lastMainUrl=null;origin=null;loading=false;mainFrameFailed=false;
        int pad=(int)(16*getResources().getDisplayMetrics().density);
        root.removeAllViews();
        ScrollView scroll=new ScrollView(this);root.addView(scroll);LinearLayout box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);box.setPadding(pad,pad,pad,pad);scroll.addView(box);
        ImageView emblem=new ImageView(this);emblem.setImageResource(getApplicationInfo().icon);emblem.setContentDescription(null);
        box.addView(emblem,new LinearLayout.LayoutParams(pad*5,pad*5));
        TextView h=new TextView(this);h.setText("Vua Cờ Bạc");h.setTextSize(30);h.setTextColor(INK);h.setTypeface(null,android.graphics.Typeface.BOLD);box.addView(h);
        TextView p=new TextView(this);p.setPadding(0,pad/2,0,pad);
        p.setText(t("Chỉ giao dịch mô phỏng. Mở trạm điều khiển rồi nhập mã ghép nối hiện trên máy chạy bot. Không nhập khóa sàn.",
            "Paper trading only. Open the control center, then enter the pairing code shown on the bot host. No exchange keys."));
        p.setTextColor(MUTED);p.setTextSize(16);box.addView(p);
        EditText e=new EditText(this);e.setId(View.generateViewId());e.setSingleLine(true);
        e.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_URI);
        TextView hostLabel=new TextView(this);hostLabel.setLabelFor(e.getId());hostLabel.setText(t("Địa chỉ máy chủ","Host address"));
        hostLabel.setTextSize(16);hostLabel.setTextColor(INK);box.addView(hostLabel);
        e.setHint(LOCAL);e.setText(getPreferences(MODE_PRIVATE).getString("host",LOCAL));box.addView(e);
        Button open=new Button(this);open.setMinHeight(pad*3);open.setText(t("Mở trạm điều khiển","Open control center"));open.setAllCaps(false);open.setTextColor(Color.WHITE);open.setBackgroundTintList(android.content.res.ColorStateList.valueOf(ACCENT));box.addView(open);open.setOnClickListener(v->{
            String url=endpoint(e.getText().toString());if(url==null){e.setError(t("Dùng HTTPS riêng hoặc đúng địa chỉ USB mặc định.","Use a private HTTPS origin or the default USB endpoint."));return;}
            if(!url.equals(LOCAL))new AlertDialog.Builder(this).setMessage(t("Chỉ ghép nối máy chủ riêng bạn tin cậy: ","Only pair with a private host you trust: ")+url)
                .setPositiveButton(t("Kết nối","Connect"),(dialog,n)->open(url)).setNegativeButton(android.R.string.cancel,null).show();else open(url);
        });
        TextView tip=new TextView(this);tip.setPadding(0,pad,0,pad);
        tip.setText(t("USB (mặc định): mở máy chạy bot, nối điện thoại, cho phép gỡ lỗi USB và chạy adb reverse tcp:8770 tcp:8770 trên máy.\n\nKhông dây: nhập địa chỉ HTTPS của VPN riêng bạn đã cấu hình.\n\nMáy chạy bot phải luôn bật. Điện thoại không tự chạy bot.",
            "USB (default): start the bot host, connect the phone, allow USB debugging and run adb reverse tcp:8770 tcp:8770 on the host.\n\nWireless: enter the HTTPS origin of your own configured private VPN.\n\nThe host must stay on. The phone does not run the bot."));
        tip.setTextSize(14);tip.setTextColor(MUTED);box.addView(tip);
    }
    private boolean currentDocument(WebView w,String url){
        return w==page && url!=null && allowed(Uri.parse(url)) && url.equals(w.getUrl());
    }
    private void connecting(WebView w,String url){
        if(w!=page)return;
        loadGeneration++;
        lastMainUrl=url;committedUrl=null;finishedUrl=null;
        loading=true;mainFrameFailed=false;visualPending=false;
        refreshButton.setEnabled(false);
        connectionStatus.setText(t("Đang mở trang máy chủ… Nếu cần hủy, dùng nút Máy chủ.",
            "Opening the host page… Use Host to cancel if needed."));
        connectionStatus.setVisibility(View.VISIBLE);
        // The previous document is not evidence that the host is reachable now.
        w.setVisibility(View.INVISIBLE);
    }
    private void connectionError(WebView w,String url,String message){
        if(w!=page || !allowed(Uri.parse(url)))return;
        if(!loading){
            if(mainFrameFailed)return;
            connecting(w,url);
        }
        lastMainUrl=url;mainFrameFailed=true;committedUrl=null;finishedUrl=null;
        connectionStatus.setText(message);
        connectionStatus.setVisibility(View.VISIBLE);
        w.setVisibility(View.INVISIBLE);
        // Stay serialized until the failed main-frame finish. Chromium can
        // still deliver a synthetic start/finish after an HTTP/main error.
    }
    private void showDocumentWhenReady(WebView w){
        if(w!=page || !loading || mainFrameFailed || visualPending || finishedUrl==null ||
            !finishedUrl.equals(committedUrl) || !currentDocument(w,finishedUrl))return;
        final String url=finishedUrl;
        visualPending=true;
        w.postVisualStateCallback(loadGeneration,new WebView.VisualStateCallback(){
            @Override public void onComplete(long generation){
                if(w!=page || generation!=loadGeneration || !loading || mainFrameFailed)return;
                visualPending=false;
                if(!currentDocument(w,url) || !url.equals(finishedUrl) || !url.equals(committedUrl))return;
                loading=false;lastMainUrl=url;
                connectionStatus.setVisibility(View.GONE);
                w.setVisibility(View.VISIBLE);
                refreshButton.setEnabled(true);
            }
        });
    }
    private void open(String selected){
        origin=selected;lastMainUrl=selected+"/";getPreferences(MODE_PRIVATE).edit().putString("host",selected).apply();
        int pad=(int)(16*getResources().getDisplayMetrics().density);
        root.removeAllViews();LinearLayout bar=new LinearLayout(this);root.addView(bar);
        Button back=new Button(this);back.setText(t("Máy chủ","Host"));Button refresh=new Button(this);refresh.setText(t("Tải lại","Reload"));
        back.setAllCaps(false);refresh.setAllCaps(false);back.setMinHeight(pad*3);refresh.setMinHeight(pad*3);
        bar.setPadding(4,2,4,2);bar.addView(back);bar.addView(refresh);back.setOnClickListener(v->connect());
        refreshButton=refresh;
        refresh.setOnClickListener(v->{
            if(loading)return;
            boolean failed=mainFrameFailed;
            String url=failed?lastMainUrl:page.getUrl();
            if(url==null || !allowed(Uri.parse(url)))url=origin+"/";
            connecting(page,url); // Disable synchronously, before a second tap or callback.
            if(failed)page.loadUrl(url);else page.reload();
        });
        connectionStatus=new TextView(this);connectionStatus.setTextSize(16);connectionStatus.setTextColor(INK);
        connectionStatus.setPadding(pad,pad,pad,pad);
        connectionStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);root.addView(connectionStatus);
        page=new WebView(this);root.addView(page,new LinearLayout.LayoutParams(-1,0,1));
        WebSettings s=page.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setJavaScriptCanOpenWindowsAutomatically(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(page,false);
        page.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return !allowed(r.getUrl());}
            @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){
                return allowed(r.getUrl())?null:new WebResourceResponse("text/plain","UTF-8",403,"Blocked",java.util.Collections.emptyMap(),null);
            }
            @Override public void onPageStarted(WebView w,String url,Bitmap icon){
                if(w!=page || !allowed(Uri.parse(url)))return;
                // Ordinary WebView route navigation keeps its existing UI
                // behavior. Only the native host-open/reload starts a pending
                // overlay; a main-frame error can start a recovery overlay.
                // Never clear a failed attempt on a synthetic/redirect start.
                if(!mainFrameFailed)lastMainUrl=url;
            }
            @Override public void onPageCommitVisible(WebView w,String url){
                if(!loading || mainFrameFailed || !currentDocument(w,url))return;
                committedUrl=url;
                showDocumentWhenReady(w);
            }
            @Override public void onPageFinished(WebView w,String url){
                if(w!=page || !loading || !allowed(Uri.parse(url)))return;
                if(mainFrameFailed){
                    if(url.equals(lastMainUrl) || currentDocument(w,url)){
                        loading=false;
                        refreshButton.setEnabled(true);
                    }
                    return;
                }
                // The final URL after a same-origin redirect may differ from
                // onPageStarted. Only use the document actually on this view.
                if(!currentDocument(w,url))return;
                finishedUrl=url;
                showDocumentWhenReady(w);
            }
            @Override public void onReceivedError(WebView w,WebResourceRequest r,android.webkit.WebResourceError err){
                if(r.isForMainFrame())runOnUiThread(()->connectionError(w,r.getUrl().toString(),
                    t("Không kết nối được với máy chủ. Kiểm tra máy chạy bot, USB hoặc VPN rồi bấm Tải lại. Bạn cũng có thể đổi địa chỉ bằng nút Máy chủ.",
                      "Cannot reach the host. Check the bot host, USB or VPN, then tap Reload. Use Host to change the address.")));
            }
            @Override public void onReceivedHttpError(WebView w,WebResourceRequest r,WebResourceResponse response){
                if(r.isForMainFrame())runOnUiThread(()->connectionError(w,r.getUrl().toString(),
                    t("Máy chủ trả lỗi HTTP ","The host returned HTTP error ")+response.getStatusCode()+
                    t(". Kiểm tra máy chủ rồi bấm Tải lại.",". Check the host, then tap Reload.")));
            }
        });connecting(page,lastMainUrl);page.loadUrl(lastMainUrl);
    }
    @Override public void onBackPressed(){
        if(page!=null && (loading || mainFrameFailed))connect();
        else if(page!=null && page.canGoBack())page.goBack();else if(page!=null)connect();else super.onBackPressed();
    }
    @Override protected void onDestroy(){if(page!=null){root.removeView(page);page.destroy();}super.onDestroy();}
}
