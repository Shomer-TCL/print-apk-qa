package qa.synthetic.document;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Locale;

/** Read-only provider for two tiny, generated, content-granted PDFs. */
public final class Documents extends ContentProvider {
    @Override public boolean onCreate() { return true; }
    private String name(Uri uri) {
        String last = uri.getLastPathSegment();
        if (uri.getPathSegments().size() != 2 || !"document".equals(uri.getPathSegments().get(0))
            || (!"one.pdf".equals(last) && !"two.pdf".equals(last))) throw new IllegalArgumentException("Unknown fixture");
        return last;
    }
    @Override public String getType(Uri uri) { name(uri); return "application/pdf"; }
    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
        String n = name(uri);
        String[] columns = projection == null ? new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : projection;
        MatrixCursor cursor = new MatrixCursor(columns);
        Object[] values = new Object[columns.length];
        for (int i=0; i<columns.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(columns[i])) values[i]=n;
            else if (OpenableColumns.SIZE.equals(columns[i])) values[i]=document(n).length;
        }
        cursor.addRow(values);
        return cursor;
    }
    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("Read only");
        String n = name(uri);
        File file = new File(getContext().getCacheDir(), n);
        try (FileOutputStream out = new FileOutputStream(file)) { out.write(document(n)); }
        catch (IOException e) { throw new FileNotFoundException("Fixture unavailable"); }
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { throw new UnsupportedOperationException(); }

    private static void append(ByteArrayOutputStream out, String text) {
        byte[] b=text.getBytes(StandardCharsets.US_ASCII);out.write(b,0,b.length);
    }
    private static byte[] document(String name) {
        int pages="two.pdf".equals(name)?2:1, font=3+pages*2;
        ArrayList<String> objs=new ArrayList<>();
        objs.add("<< /Type /Catalog /Pages 2 0 R >>");
        StringBuilder kids=new StringBuilder();
        for(int i=0;i<pages;i++) kids.append(3+i*2).append(" 0 R ");
        objs.add("<< /Type /Pages /Count "+pages+" /Kids ["+kids+"] >>");
        for(int i=0;i<pages;i++) {
            String stream="BT /F1 16 Tf 45 700 Td (Synthetic QA page "+(i+1)+" of "+pages+") Tj ET\n";
            objs.add("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 "+font+" 0 R >> >> /Contents "+(4+i*2)+" 0 R >>");
            objs.add("<< /Length "+stream.getBytes(StandardCharsets.US_ASCII).length+" >>\nstream\n"+stream+"endstream");
        }
        objs.add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>");
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        append(out,"%PDF-1.4\n");
        ArrayList<Integer> offsets=new ArrayList<>();
        for(int i=0;i<objs.size();i++){offsets.add(out.size());append(out,(i+1)+" 0 obj\n"+objs.get(i)+"\nendobj\n");}
        int xref=out.size();
        append(out,"xref\n0 "+(objs.size()+1)+"\n0000000000 65535 f \n");
        for(Integer offset:offsets)append(out,String.format(Locale.ROOT,"%010d 00000 n \n",offset));
        append(out,"trailer\n<< /Size "+(objs.size()+1)+" /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n");
        return out.toByteArray();
    }
}
