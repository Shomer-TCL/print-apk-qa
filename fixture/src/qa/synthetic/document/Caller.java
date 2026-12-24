package qa.synthetic.document;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.TextView;

/** Disposable test caller. It creates no external data and grants only one fixture URI. */
public final class Caller extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        TextView marker = new TextView(this);
        marker.setText("Synthetic QA caller");
        setContentView(marker);
        if (state == null) launch(getIntent());
    }

    @Override protected void onNewIntent(Intent request) {
        super.onNewIntent(request);
        setIntent(request);
        launch(request);
    }

    private void launch(Intent request) {
        String target = request.getStringExtra("target");
        String method = request.getStringExtra("method");
        String document = request.getStringExtra("document");
        boolean ownTask = request.getBooleanExtra("ownTask", true);
        if (target == null || !target.matches("[A-Za-z][A-Za-z0-9_.]+")) return;
        if (!"one.pdf".equals(document) && !"two.pdf".equals(document)) return;
        if (!"view".equals(method) && !"send".equals(method)) return;
        Uri uri = Uri.parse("content://qa.synthetic.document.content/document/" + document);
        Intent intent = new Intent("send".equals(method) ? Intent.ACTION_SEND : Intent.ACTION_VIEW);
        if ("send".equals(method)) {
            intent.setType("application/pdf");
            intent.putExtra(Intent.EXTRA_STREAM, uri);
        } else {
            intent.setDataAndType(uri, "application/pdf");
        }
        intent.setClipData(ClipData.newRawUri("Synthetic PDF", uri));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        if (ownTask) intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        intent.setPackage(target);
        startActivity(intent);
        // The caller remains visibly beneath the target only for caller-owned navigation.
        if (ownTask) finish();
    }
}
