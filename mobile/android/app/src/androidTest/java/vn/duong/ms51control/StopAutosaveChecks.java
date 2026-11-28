package vn.duong.ms51control;

import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.widget.Button;
import android.widget.EditText;
import org.json.*;
import java.io.IOException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Real Activity/executor/transport flow; no network account or controller writes. */
final class StopAutosaveChecks {
    interface Check { boolean get() throws Exception; }
    static void check(boolean result,String message){if(!result)throw new AssertionError(message);}
    static void await(Check condition,String message)throws Exception{
        long deadline=SystemClock.elapsedRealtime()+9000;
        while(!condition.get() && SystemClock.elapsedRealtime()<deadline)SystemClock.sleep(30);
        check(condition.get(),message);
    }
    static void ui(Instrumentation t,Runnable action){
        AtomicReference<Throwable> error=new AtomicReference<>();
        t.runOnMainSync(()->{try{action.run();}catch(Throwable e){error.set(e);}});
        if(error.get()!=null)throw new AssertionError(error.get());
    }
    static Object get(MainActivity a,String name){try{return ManagedChecks.get(a,name);}catch(Exception e){throw new RuntimeException(e);}}
    static void call(MainActivity a,String name){try{ManagedChecks.invoke(a,name,new Class[]{});}catch(Exception e){throw new RuntimeException(e);}}
    static void set(MainActivity a,String name,Object value){try{ManagedChecks.set(a,name,value);}catch(Exception e){throw new RuntimeException(e);}}
    static void paint(MainActivity a,Fake device){try{
        JSONObject status=device.status(),debug=device.debug();
        ManagedChecks.invoke(a,"rememberStatus",new Class[]{JSONObject.class},status);set(a,"lastDebug",debug);
        set(a,"dashboardHdf",false);set(a,"dashboardHdfAt",SystemClock.elapsedRealtime());
        ManagedChecks.invoke(a,"renderDashboard",new Class[]{JSONObject.class,JSONObject.class},status,debug);
    }catch(Exception e){throw new RuntimeException(e);}}
    static void edit(MainActivity a,String value){((EditText)get(a,"triggerThreshold")).setText(value);}
    static String readbackKey(MainActivity a,JSONObject value)throws Exception{
        java.lang.reflect.Method method=MainActivity.class.getDeclaredMethod("thermalStatusKey",JSONObject.class);method.setAccessible(true);return (String)method.invoke(a,value);
    }
    static void run(Instrumentation t){
        MainActivity activity=null;Bundle report=new Bundle();Fake device=new Fake();
        try{
            activity=(MainActivity)t.startActivitySync(new Intent(t.getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            MainActivity a=activity;
            ui(t,()->{try{
                set(a,"demoMode",false);set(a,"bleMode",true);set(a,"accountId","");
                set(a,"activeDevice",new DeviceStore.Device(Fake.ID,"Test","","",""));
                EspApi api=(EspApi)get(a,"api");api.setDemo(false);api.setBle(device);api.setExpectedDeviceId(Fake.ID);
                Class<?> tab=Class.forName("vn.duong.ms51control.MainActivity$Tab");
                ManagedChecks.invoke(a,"showControl",new Class[]{tab},Enum.valueOf((Class)tab,"OVERVIEW"));
            }catch(Exception e){throw new RuntimeException(e);}});
            await(()->(Boolean)get(a,"triggerLoaded"),"Initial threshold hydration completes");
            ui(t,()->{try{
                JSONObject baseline=device.status().getJSONObject("trigger");
                check(!readbackKey(a,baseline).isEmpty(),"Valid typed readback accepted");
                String[] fields={"source","roles_version","threshold_centi","defrost_centi","safety_enabled","defrost_enabled","thermal_enabled"};
                Object[] invalid={"50K","2",3100.25,"2500","true",1,"true"};
                for(int i=0;i<fields.length;i++){
                    JSONObject bad=new JSONObject(baseline.toString());bad.put(fields[i],invalid[i]);
                    check(readbackKey(a,bad).isEmpty(),"Invalid readback field rejected: "+fields[i]);
                    bad=new JSONObject(baseline.toString());bad.remove(fields[i]);
                    check(readbackKey(a,bad).isEmpty(),"Missing readback field rejected: "+fields[i]);
                }
                JSONObject huge=new JSONObject(baseline.toString()).put("threshold_centi",20000);
                check(readbackKey(a,huge).isEmpty(),"Out-of-range readback rejected");
            }catch(Exception e){throw new RuntimeException(e);}});
            SystemClock.sleep(1000);check(device.thermalAttempts==0,"Hydration must not autosave");
            ui(t,()->{
                check(((Button)get(a,"overviewStop")).getText().toString().equals("STOP"),"Overview save replaced by STOP");
                edit(a,"32");edit(a,"33");edit(a,"34");
            });
            SystemClock.sleep(250);check(device.thermalAttempts==0,"Debounce doesn't save intermediate tap values");
            await(()->device.thermalWrites==1 && !(Boolean)get(a,"triggerSaving"),"Coalesced autosave completes");
            check(device.saved.getInt("threshold_centi")==3400,"Last edited threshold is stored");
            ui(t,()->edit(a,"34.00"));SystemClock.sleep(1000);check(device.thermalAttempts==1,"Equal numeric value does not write NVS again");
            for(String invalid:new String[]{"", "-", "34.", "126", "2.333"}){
                ui(t,()->edit(a,invalid));SystemClock.sleep(850);
                check(device.thermalAttempts==1,"Incomplete/invalid input cannot autosave: "+invalid);
            }
            ui(t,()->edit(a,"34"));SystemClock.sleep(850);check(device.thermalAttempts==1,"Returning to stored value needs no write");

            // Hold an arrow past debounce while values keep changing, then release.
            ui(t,()->{
                NumberStepper stepper=(NumberStepper)((EditText)get(a,"triggerThreshold")).getParent();
                MotionEvent down=MotionEvent.obtain(SystemClock.uptimeMillis(),SystemClock.uptimeMillis(),MotionEvent.ACTION_DOWN,20,20,0);
                stepper.increase.onTouchEvent(down);down.recycle();
            });
            SystemClock.sleep(1100);check(device.thermalAttempts==1,"Holding an arrow never sends intermediate values");
            ui(t,()->{
                NumberStepper stepper=(NumberStepper)((EditText)get(a,"triggerThreshold")).getParent();
                MotionEvent up=MotionEvent.obtain(SystemClock.uptimeMillis(),SystemClock.uptimeMillis(),MotionEvent.ACTION_UP,20,20,0);
                stepper.increase.onTouchEvent(up);up.recycle();
            });
            await(()->device.thermalWrites==2 && !(Boolean)get(a,"triggerSaving"),"Release saves final arrow value once");

            // A newer edit while an older request is in flight must not be clobbered.
            device.blockThermal=new CountDownLatch(1);device.thermalEntered=new CountDownLatch(1);
            ui(t,()->edit(a,"40"));check(device.thermalEntered.await(5,TimeUnit.SECONDS),"First save entered transport");
            ui(t,()->{check(((EditText)get(a,"triggerThreshold")).isEnabled(),"Edits stay usable during save");edit(a,"41");edit(a,"42");});
            device.blockThermal.countDown();
            await(()->device.thermalWrites==4 && !(Boolean)get(a,"triggerSaving"),"In-flight plus latest draft saved serially");
            check(device.saved.getInt("threshold_centi")==4200,"Latest draft wins over older readback");
            check(((EditText)get(a,"triggerThreshold")).getText().toString().equals("42"),"Readback cannot overwrite newer field edit");
            device.blockThermal=null;

            device.rejectThermal=true;int before=device.thermalAttempts;
            ui(t,()->edit(a,"43"));
            await(()->((String)get(a,"lastUiMessage")).contains("Chưa xác nhận lưu"),"Rejected autosave reports failure");
            SystemClock.sleep(1800);check(device.thermalAttempts==before+1,"Failed draft never retries automatically");
            device.rejectThermal=false;
            ui(t,()->{edit(a,"44");call(a,"stopDashboard");});
            SystemClock.sleep(900);check(device.thermalAttempts==before+1,"Leaving cancels pending draft");
            ui(t,()->{paint(a,device);call(a,"refreshDashboard");});
            SystemClock.sleep(1000);check(device.thermalAttempts==before+1,"Fresh read/reconnection never replays abandoned draft");
            check(((EditText)get(a,"triggerThreshold")).getText().toString().equals("42"),"Reconnect restores actual stored value");

            device.olderMcu=true;
            ui(t,()->{call(a,"stopDashboard");paint(a,device);check(!((Button)get(a,"overviewStop")).isEnabled(),"Old MCU cannot receive STOP");});
            check(device.stopWrites==0,"No fake STOP for older MCU");device.olderMcu=false;
            ui(t,()->{paint(a,device);call(a,"refreshDashboard");((Button)get(a,"overviewStop")).performClick();});
            await(()->device.stopped && !(Boolean)get(a,"stopSending") && Boolean.TRUE.equals(get(a,"confirmedStopped")),"STOP requires hardware ACK and readback");
            check(((Button)get(a,"overviewStop")).getText().toString().equals("START"),"Confirmed STOP exposes START");
            check(!((Button)get(a,"coolModeButton")).isEnabled() && !((Button)get(a,"iceModeButton")).isEnabled(),"Modes cannot bypass STOP");
            check(!((SevenSegmentView)get(a,"greenDisplay")).isCounting() && !((SevenSegmentView)get(a,"redDisplay")).isCounting(),"STOP freezes displayed timer animation");
            ui(t,()->shot(a,"01-confirmed-stop-start-button.png"));

            device.rejectStop=true;
            ui(t,()->((Button)get(a,"overviewStop")).performClick());
            await(()->!(Boolean)get(a,"stopSending") && ((String)get(a,"lastUiMessage")).contains("Chưa xác nhận lệnh"),"Failed START isn't shown as running");
            check(device.stopped && device.stopWrites==1,"Failed START leaves controller stopped");device.rejectStop=false;
            ui(t,()->{paint(a,device);((Button)get(a,"overviewStop")).performClick();});
            await(()->!device.stopped && !(Boolean)get(a,"stopSending") && Boolean.FALSE.equals(get(a,"confirmedStopped")),"START confirms actual resumed state");
            check(((Button)get(a,"overviewStop")).getText().toString().equals("STOP"),"Confirmed START restores STOP label");
            ui(t,()->shot(a,"02-confirmed-start-stop-button.png"));

            device.noThermal=true;device.locked=true;
            ui(t,()->{paint(a,device);check(!(Boolean)get(a,"thermalCanEdit"),"Thermal unavailable fixture");check(((Button)get(a,"overviewStop")).isEnabled(),"STOP available without sensors and even when MCU is locked");});
            device.ignoreStop=true;int oldStopAttempts=device.stopAttempts;
            ui(t,()->((Button)get(a,"overviewStop")).performClick());
            await(()->!(Boolean)get(a,"stopSending") && ((String)get(a,"lastUiMessage")).contains("Chưa đọc được trạng thái"),"ACK without matching readback cannot fake STOP");
            check(!device.stopped && device.stopAttempts==oldStopAttempts+1,"No automatic replay of uncertain STOP");
            ui(t,()->{call(a,"stopDashboard");paint(a,device);((Runnable)get(a,"expireStopControls")).run();check(!((Button)get(a,"overviewStop")).isEnabled(),"Expired STOP telemetry disables action");});
            device.noThermal=false;device.locked=false;device.ignoreStop=false;
            ui(t,()->{call(a,"cancelThermalDraft");paint(a,device);call(a,"refreshDashboard");});
            device.malformedReadback=true;int malformedAttempts=device.thermalAttempts;
            ui(t,()->{set(a,"lastUiMessage","");edit(a,"45");});
            await(()->device.thermalAttempts==malformedAttempts+1 && !(Boolean)get(a,"triggerSaving") && ((String)get(a,"lastUiMessage")).contains("Chưa xác nhận lưu"),"Incomplete readback cannot report autosave success");
            check((Boolean)get(a,"thermalDirty"),"Malformed readback does not mark draft confirmed");
            SystemClock.sleep(1000);check(device.thermalAttempts==malformedAttempts+1,"Unconfirmed save is not replayed automatically");
            device.malformedReadback=false;
            report.putString("stream","PASS: threshold debounce/equal/invalid/hold, hydration, in-flight draft coalescing, strict/malformed readback, failed-save no retry, leave/reconnect cancellation; STOP/START actual ACK+readback, old MCU, locked/no-sensor controller, failure/uncertain ACK, stale telemetry and mode/timer lock.\n");
            t.finish(-1,report);
        }catch(Throwable error){report.putString("stream","FAIL: "+error+"\n");t.finish(0,report);}
        finally{if(device.blockThermal!=null)device.blockThermal.countDown();if(activity!=null){MainActivity a=activity;ui(t,a::finish);}}
    }

    static void shot(MainActivity a,String name){
        try{
            android.view.View view=a.getWindow().getDecorView();
            android.graphics.Bitmap image=android.graphics.Bitmap.createBitmap(view.getWidth(),view.getHeight(),android.graphics.Bitmap.Config.ARGB_8888);
            view.draw(new android.graphics.Canvas(image));
            java.io.File folder=new java.io.File(a.getExternalFilesDir(null),"stop-preview");folder.mkdirs();
            try(java.io.FileOutputStream file=new java.io.FileOutputStream(new java.io.File(folder,name))){image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,file);}image.recycle();
        }catch(Exception e){throw new RuntimeException(e);}
    }

    static final class Fake implements EspApi.LocalTransport {
        static final String ID="ms51-3844be1fe4e0";
        volatile JSONObject saved;
        volatile int thermalAttempts,thermalWrites,stopAttempts,stopWrites;
        volatile boolean rejectThermal,rejectStop,ignoreStop,stopped,olderMcu,noThermal,locked,malformedReadback;
        volatile CountDownLatch blockThermal,thermalEntered;
        Fake(){try{saved=new JSONObject().put("source","10K").put("threshold_centi",3100).put("defrost_centi",2500).put("safety_enabled",true).put("defrost_enabled",true).put("roles_version",2);}catch(Exception e){throw new RuntimeException(e);}}
        JSONObject sensor(int gpio,int temp)throws Exception{return new JSONObject().put("gpio",gpio).put("enabled",true).put("valid",true).put("age_ms",0).put("sensor","ok").put("temperature_centi",temp);}
        JSONObject status()throws Exception{
            JSONObject trigger=new JSONObject(saved.toString()).put("enabled",true).put("thermal_supported",!noThermal).put("thermal_enabled",true).put("safety_supported",true).put("synced",true).put("sensor_valid",true).put("defrost_valid",true);
            if(malformedReadback)trigger.remove("defrost_enabled");
            return new JSONObject().put("ok",true).put("busy",false).put("stop_write_supported",true).put("ble_thermal_write_supported",true).put("device",new JSONObject().put("id",ID))
                    .put("analog",sensor(5,2500)).put("analog20k",sensor(6,2700)).put("analog50k",sensor(4,3000)).put("trigger",trigger);
        }
        JSONObject debug()throws Exception{
            JSONArray v=new JSONArray();String[][] rows={{"selected_mode","0"},{"mode_source","APP"},{"mode",locked?"PASSWORD":"COOL"},{"green_min","5"},{"red_min","6"},{"countdown_active",stopped?"NONE":"GREEN"},{"relay1",stopped?"0":"1"},{"relay2","0"},{"relay3","0"}};
            for(String[] row:rows)v.put(new JSONObject().put("name",row[0]).put("value",row[1]).put("age_ms",0));
            if(!olderMcu)v.put(new JSONObject().put("name","stop_v").put("value","1").put("age_ms",0)).put(new JSONObject().put("name","stopped").put("value",stopped?"1":"0").put("age_ms",0));
            return new JSONObject().put("ok",true).put("enabled",true).put("last_rx_age_ms",0).put("variables",v);
        }
        public JSONObject request(String method,String path,JSONObject body)throws IOException{
            try{
                if(path.equals("/api/status"))return status();
                if(path.equals("/api/debug"))return debug();
                if(path.equals("/api/runtime-config"))return new JSONObject().put("ok",true).put("data",RuntimeConfigCodec.toHex(RuntimeConfigCodec.defaults().raw));
                if(path.equals("/api/thermal")){
                    ++thermalAttempts;if(rejectThermal)throw new IOException("Test: thermal rejected");
                    CountDownLatch entered=thermalEntered,gate=blockThermal;
                    if(entered!=null)entered.countDown();if(gate!=null && !gate.await(6,TimeUnit.SECONDS))throw new IOException("Test latch timeout");
                    saved=new JSONObject(body.toString());++thermalWrites;return new JSONObject().put("ok",true);
                }
                if(path.equals("/api/stop")){
                    ++stopAttempts;if(rejectStop)throw new IOException("Test: START rejected");
                    if(!ignoreStop){stopped=body.getBoolean("stopped");++stopWrites;}
                    return new JSONObject().put("ok",true).put("stopped",body.getBoolean("stopped"));
                }
                throw new IOException("Unexpected route "+path);
            }catch(IOException e){throw e;}catch(Exception e){throw new IOException(e);}
        }
    }
}
