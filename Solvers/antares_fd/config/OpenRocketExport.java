/* Independent read-only bridge to the official OpenRocket 24.12 API.
 * Run with Java source-file mode and the official JAR on the classpath.
 * No trajectories are integrated and the source design is never saved.
 */
import java.io.File;
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Map;
import com.google.inject.Guice;
import com.google.inject.AbstractModule;
import com.google.inject.multibindings.Multibinder;
import info.openrocket.core.formatting.RocketSubstitutor;
import info.openrocket.swing.startup.GuiModule;
import info.openrocket.core.startup.Application;
import info.openrocket.core.file.GeneralRocketLoader;
import info.openrocket.core.document.OpenRocketDocument;
import info.openrocket.core.rocketcomponent.*;
import info.openrocket.core.masscalc.MassCalculator;
import info.openrocket.core.masscalc.RigidBody;
import info.openrocket.core.aerodynamics.*;
import info.openrocket.core.logging.WarningSet;
import info.openrocket.core.models.atmosphere.ExtendedISAModel;

public class OpenRocketExport {
    public static void main(String[] args) throws Exception {
        if (args.length != 4) throw new IllegalArgumentException("source.ork configuration_uuid output_directory reference_altitude_m");
        Locale.setDefault(Locale.US);
        System.setProperty("java.awt.headless", "true");
        System.setProperty("openrocket.bypass.presets", "true");
        System.setProperty("openrocket.bypass.motors", "true");
        GuiModule module = new GuiModule();
        Application.setInjector(Guice.createInjector(module, new AbstractModule() {
            protected void configure() {
                Multibinder.newSetBinder(binder(), RocketSubstitutor.class);
            }
        }));
        module.startLoader();
        GeneralRocketLoader loader = new GeneralRocketLoader(new File(args[0]));
        OpenRocketDocument document = loader.load();
        Rocket rocket = document.getRocket();
        FlightConfiguration config = rocket.getFlightConfiguration(new FlightConfigurationId(args[1]));
        Path output = Path.of(args[2]);
        Files.createDirectories(output);
        RigidBody body = MassCalculator.calculateStructure(config);
        try (PrintWriter writer = new PrintWriter(output.resolve("structure.csv").toFile())) {
            writer.println("mass_kg,cg_m,I11_kgm2,I22_kgm2,I33_kgm2");
            writer.printf("%.17g,%.17g,%.17g,%.17g,%.17g%n", body.cm.weight, body.cm.x, body.Iyy, body.Izz, body.Ixx);
        }
        BarrowmanCalculator calculator = new BarrowmanCalculator();
        FlightConditions conditions = new FlightConditions(config);
        conditions.setAtmosphericConditions(new ExtendedISAModel().getConditions(Double.parseDouble(args[3])));
        conditions.setAOA(0.0);
        try (PrintWriter writer = new PrintWriter(output.resolve("aerodynamics.csv").toFile())) {
            writer.println("mach,cd,friction_cd,pressure_cd,base_cd,cp_m,reference_area_m2");
            for (int i=0; i<=300; i++) {
                conditions.setMach(i*0.01);
                AerodynamicForces f = calculator.getAerodynamicForces(config,conditions,new WarningSet());
                writer.printf("%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g%n",i*0.01,f.getCD(),f.getFrictionCD(),f.getPressureCD(),f.getBaseCD(),f.getCP().x,conditions.getRefArea());
            }
        }
        conditions.setMach(0.3);
        conditions.setAOA(1e-8);
        Map<RocketComponent,AerodynamicForces> analysis = calculator.getForceAnalysis(config,conditions,new WarningSet());
        try (PrintWriter writer = new PrintWriter(output.resolve("surfaces.csv").toFile())) {
            writer.println("id,type,cp_m,cna_per_rad");
            for (Map.Entry<RocketComponent,AerodynamicForces> entry:analysis.entrySet()) {
                RocketComponent component = entry.getKey();
                AerodynamicForces f = entry.getValue();
                writer.printf("%s,%s,%.17g,%.17g%n",component.getID(),component.getClass().getSimpleName(),f.getCP().x,f.getCN()/1e-8);
                if (component instanceof Transition && !(component instanceof NoseCone)) {
                    Transition transition = (Transition) component;
                    try (PrintWriter shape = new PrintWriter(output.resolve("shape_"+component.getID()+".csv").toFile())) {
                        shape.println("x_local_m,radius_m");
                        for(int j=0;j<=128;j++) {
                            double x=transition.getLength()*j/128.;
                            shape.printf("%.17g,%.17g%n",x,transition.getRadius(x));
                        }
                    }
                }
            }
        }
        try (PrintWriter writer = new PrintWriter(output.resolve("loader_warnings.txt").toFile())) {
            writer.println(loader.getWarnings());
        }
        System.out.println("OpenRocket export complete: "+output);
    }
}
