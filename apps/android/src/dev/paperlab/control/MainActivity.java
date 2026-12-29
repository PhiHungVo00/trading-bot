package dev.paperlab.control;

import android.app.Activity;
import android.app.AlertDialog;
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
        int pad=(int)(16*getResources().getDisplayMetrics().density);
        root.removeAllViews();
        ScrollView scroll=new ScrollView(this);root.addView(scroll);LinearLayout box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);box.setPadding(pad,pad,pad,pad);scroll.addView(box);
        ImageView emblem=new ImageView(this);emblem.setImageResource(getApplicationInfo().icon);emblem.setContentDescription(null);
        box.addView(emblem,new LinearLayout.LayoutParams(pad*5,pad*5));
        TextView h=new TextView(this);h.setText("Vua Cờ Bạc");h.setTextSize(30);h.setTextColor(INK);h.setTypeface(null,android.graphics.Typeface.BOLD);box.addView(h);
        TextView p=new TextView(this);p.setPadding(0,pad/2,0,pad);p.setText(t("Giao dịch mô phỏng. Ghép với máy đang chạy bot để xem sổ và điều khiển. Không nhập khóa sàn.","Paper trading. Pair the host that runs the bot to view ledgers and manage your session. No exchange keys."));p.setTextColor(MUTED);p.setTextSize(16);box.addView(p);
        EditText e=new EditText(this);e.setSingleLine(true);e.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_URI);
        e.setHint(t("Địa chỉ máy chủ","Host address"));e.setText(getPreferences(MODE_PRIVATE).getString("host",LOCAL));box.addView(e);
        Button open=new Button(this);open.setText(t("Mở trạm điều khiển","Open control center"));open.setAllCaps(false);open.setTextColor(Color.WHITE);open.setBackgroundTintList(android.content.res.ColorStateList.valueOf(ACCENT));box.addView(open);open.setOnClickListener(v->{
            String url=endpoint(e.getText().toString());if(url==null){e.setError(t("Dùng HTTPS riêng hoặc đúng địa chỉ USB mặc định.","Use a private HTTPS origin or the default USB endpoint."));return;}
            if(!url.equals(LOCAL))new AlertDialog.Builder(this).setMessage(t("Chỉ ghép nối máy chủ riêng bạn tin cậy: ","Only pair with a private host you trust: ")+url)
                .setPositiveButton(t("Kết nối","Connect"),(dialog,n)->open(url)).setNegativeButton(android.R.string.cancel,null).show();else open(url);
        });
        TextView tip=new TextView(this);tip.setPadding(pad,pad,pad,pad);tip.setText(t("USB: nối điện thoại với máy chạy bot, cho phép gỡ lỗi USB và chạy adb reverse tcp:8770 tcp:8770 trên máy. Không dây: dùng HTTPS trong VPN riêng do bạn cấu hình. Máy chạy bot phải luôn bật.","USB: connect to the bot host, allow USB debugging, then run adb reverse tcp:8770 tcp:8770 on that host. Wireless: use HTTPS on your own private VPN. The host must stay on."));tip.setTextColor(MUTED);box.addView(tip);
    }
    private void open(String selected){
        origin=selected;getPreferences(MODE_PRIVATE).edit().putString("host",selected).apply();
        root.removeAllViews();LinearLayout bar=new LinearLayout(this);root.addView(bar);
        Button back=new Button(this);back.setText(t("Máy chủ","Host"));Button refresh=new Button(this);refresh.setText(t("Tải lại","Reload"));
        back.setAllCaps(false);refresh.setAllCaps(false);bar.setPadding(4,2,4,2);bar.addView(back);bar.addView(refresh);back.setOnClickListener(v->connect());refresh.setOnClickListener(v->page.reload());
        page=new WebView(this);root.addView(page,new LinearLayout.LayoutParams(-1,0,1));
        WebSettings s=page.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setJavaScriptCanOpenWindowsAutomatically(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(page,false);
        page.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return !allowed(r.getUrl());}
            @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){
                return allowed(r.getUrl())?null:new WebResourceResponse("text/plain","UTF-8",403,"Blocked",java.util.Collections.emptyMap(),null);
            }
            @Override public void onReceivedError(WebView w,WebResourceRequest r,android.webkit.WebResourceError err){
                if(r.isForMainFrame())runOnUiThread(()->Toast.makeText(MainActivity.this,t("Không kết nối được. Kiểm tra máy chủ, USB hoặc VPN.","Cannot reach host. Check the server, USB or VPN."),Toast.LENGTH_LONG).show());
            }
        });page.loadUrl(selected+"/");
    }
    @Override public void onBackPressed(){if(page!=null && page.canGoBack())page.goBack();else if(page!=null)connect();else super.onBackPressed();}
    @Override protected void onDestroy(){if(page!=null){root.removeView(page);page.destroy();}super.onDestroy();}
}
