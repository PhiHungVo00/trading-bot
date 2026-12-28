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
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(Color.rgb(16,27,37));
        root.setOnApplyWindowInsetsListener((v,i)->{if(android.os.Build.VERSION.SDK_INT>=30){
            android.graphics.Insets d=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());root.setPadding(d.left,d.top,d.right,d.bottom);}return i;});
        setContentView(root);connect();
    }
    private void connect(){
        if(page!=null){root.removeView(page);page.destroy();page=null;}
        int pad=(int)(16*getResources().getDisplayMetrics().density);
        root.removeAllViews();
        TextView h=new TextView(this);h.setPadding(pad,pad,pad,pad);h.setText("Paper Lab");h.setTextSize(32);h.setTextColor(Color.WHITE);root.addView(h);
        TextView p=new TextView(this);p.setPadding(pad,0,pad,pad);p.setText(t("Chỉ điều khiển tiền mô phỏng. Chọn máy chạy bot; không nhập khóa sàn.","Paper only. Connect to the host running the bot. Never enter exchange keys."));p.setTextSize(18);root.addView(p);
        EditText e=new EditText(this);e.setSingleLine(true);e.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_URI);
        e.setHint(t("Địa chỉ máy chủ","Host address"));e.setText(getPreferences(MODE_PRIVATE).getString("host",LOCAL));root.addView(e);
        Button open=new Button(this);open.setText(t("Mở trạm điều khiển","Open control center"));root.addView(open);open.setOnClickListener(v->{
            String url=endpoint(e.getText().toString());if(url==null){e.setError(t("Dùng HTTPS riêng hoặc đúng địa chỉ USB mặc định.","Use a private HTTPS origin or the default USB endpoint."));return;}
            if(!url.equals(LOCAL))new AlertDialog.Builder(this).setMessage(t("Chỉ ghép nối máy chủ riêng bạn tin cậy: ","Only pair with a private host you trust: ")+url)
                .setPositiveButton(t("Kết nối","Connect"),(dialog,n)->open(url)).setNegativeButton(android.R.string.cancel,null).show();else open(url);
        });
        TextView tip=new TextView(this);tip.setPadding(pad,pad,pad,pad);tip.setText(t("USB: nối điện thoại với máy chạy bot, cho phép gỡ lỗi USB và chạy adb reverse tcp:8770 tcp:8770 trên máy. Không dây: dùng HTTPS trong VPN riêng do bạn cấu hình. Máy chạy bot phải luôn bật.","USB: connect to the bot host, allow USB debugging, then run adb reverse tcp:8770 tcp:8770 on that host. Wireless: use HTTPS on your own private VPN. The host must stay on."));root.addView(tip);
    }
    private void open(String selected){
        origin=selected;getPreferences(MODE_PRIVATE).edit().putString("host",selected).apply();
        root.removeAllViews();LinearLayout bar=new LinearLayout(this);root.addView(bar);
        Button back=new Button(this);back.setText(t("Máy chủ","Host"));Button refresh=new Button(this);refresh.setText(t("Tải lại","Reload"));
        bar.addView(back);bar.addView(refresh);back.setOnClickListener(v->connect());refresh.setOnClickListener(v->page.reload());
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
